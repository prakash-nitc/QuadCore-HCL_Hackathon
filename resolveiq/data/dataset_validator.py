"""Dataset validation and loading.

Owner: Venkatesh.

Checks (SOLUTION_DESIGN.md section 8.7): schema validity, taxonomy membership,
priority == matrix(impact, urgency) + overrides, timestamp order, resolved
tickets have root cause/resolution, no PII patterns, unique IDs, no leakage of
evaluation text into history (exact or near-exact).

Run: python -m resolveiq.data.dataset_validator [--dataset-dir datasets]
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from datetime import timedelta
from pathlib import Path

from pydantic import ValidationError

from resolveiq.core.errors import DataValidationError
from resolveiq.core.priority_engine import calculate_priority
from resolveiq.core.schemas import (
    ACTIVE_STATUSES,
    Completeness,
    EvaluationExample,
    HistoricalTicket,
    LabelledHistoricalTicket,
    Sensitivity,
)
from resolveiq.core.settings import get_settings
from resolveiq.data.ticket_preprocessor import mask_pii

OWNER = "Venkatesh"
NEAR_DUPLICATE_JACCARD = 0.8      # word-trigram Jaccard at/above this = near-duplicate leakage
EVAL_ONLY_FIELDS = ("issue_family_id", "duplicate_of")
_TOKEN = re.compile(r"[a-z0-9]+")


# --------------------------------------------------------------------------- loading
def _read_jsonl(path: Path):
    path = Path(path)
    if not path.exists():
        raise DataValidationError(f"{path} does not exist; run python -m resolveiq.data.generate_dataset")
    with path.open(encoding="utf-8") as handle:
        for lineno, line in enumerate(handle, start=1):
            if line.strip():
                try:
                    yield lineno, json.loads(line)
                except json.JSONDecodeError as exc:
                    raise DataValidationError(f"{path}:{lineno}: invalid JSON ({exc.msg})") from exc


def load_history(path: Path) -> list[LabelledHistoricalTicket]:
    """Load history.jsonl. Raises DataValidationError naming the first bad line."""
    records = []
    for lineno, row in _read_jsonl(path):
        try:
            records.append(LabelledHistoricalTicket.from_flat(row))
        except ValidationError as exc:
            raise DataValidationError(f"{path}:{lineno}: {exc.errors()[0]['msg']}") from exc
    return records


def load_examples(path: Path) -> list[EvaluationExample]:
    """Load dev/test/special JSONL. Raises DataValidationError naming the first bad line."""
    examples = []
    for lineno, row in _read_jsonl(path):
        try:
            examples.append(EvaluationExample.model_validate(row))
        except ValidationError as exc:
            raise DataValidationError(f"{path}:{lineno}: {exc.errors()[0]['msg']}") from exc
    return examples


# --------------------------------------------------------------------------- checks
def _normalise(text: str) -> str:
    return " ".join(_TOKEN.findall(text.lower()))


def _shingles(text: str) -> frozenset[str]:
    words = _normalise(text).split()
    return frozenset(" ".join(words[i:i + 3]) for i in range(max(1, len(words) - 2)))


def _jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def _check_history(history: list[LabelledHistoricalTicket]) -> list[str]:
    problems: list[str] = []
    settings = get_settings()
    ids = Counter(r.ticket.ticket_id for r in history)
    problems += [f"duplicate ticket_id {tid} ({n} times)" for tid, n in ids.items() if n > 1]
    by_id = {r.ticket.ticket_id: r for r in history}
    window = timedelta(hours=settings.thresholds.retrieval.duplicate_window_hours)

    for r in history:
        t, tid = r.ticket, r.ticket.ticket_id
        expected_group = settings.taxonomy.assignment_group(t.category)
        if t.assignment_group != expected_group:
            problems.append(f"{tid}: assignment_group {t.assignment_group!r} != taxonomy {expected_group!r}")
        expected = calculate_priority(t.impact, t.urgency, category=t.category, subcategory=t.subcategory,
                                      environment=t.environment, completeness=Completeness.COMPLETE).priority
        if t.priority != expected:
            problems.append(f"{tid}: priority {t.priority.value} != matrix/override result {expected.value}")
        for name, ts in (("created_at", t.created_at), ("resolved_at", t.resolved_at)):
            if ts is not None and ts.utcoffset() != timedelta(0):
                problems.append(f"{tid}: {name} is not UTC")
        if not t.is_resolved and (t.root_cause or t.root_cause_code or t.resolution_steps):
            problems.append(f"{tid}: open ticket carries a root cause or resolution")
        if t.category == "Security Incident" and t.sensitivity != Sensitivity.RESTRICTED:
            problems.append(f"{tid}: Security Incident ticket must be Restricted")
        text = " ".join([t.title, t.description, *t.symptoms, *(t.resolution_steps or []), t.root_cause or ""])
        if mask_pii(text)[1]:
            problems.append(f"{tid}: contains an e-mail, phone or IP pattern")
        dup = r.labels.duplicate_of
        if dup:
            target = by_id.get(dup)
            if target is None:
                problems.append(f"{tid}: duplicate_of {dup} does not exist")
                continue
            if t.status not in ACTIVE_STATUSES or target.ticket.status not in ACTIVE_STATUSES:
                problems.append(f"{tid}: duplicate link {tid}->{dup} must join two open/in-progress tickets")
            if target.labels.duplicate_of:
                problems.append(f"{tid}: duplicate_of {dup} is itself a duplicate (chains not allowed)")
            if target.ticket.affected_service != t.affected_service:
                problems.append(f"{tid}: duplicate of {dup} has a different affected service")
            if target.labels.issue_family_id != r.labels.issue_family_id:
                problems.append(f"{tid}: duplicate of {dup} is from a different issue family")
            if abs(t.created_at - target.ticket.created_at) > window:
                problems.append(f"{tid}: duplicate of {dup} is outside the {window} duplicate window")
    return problems


def _check_examples(history: list[LabelledHistoricalTicket], examples: list[EvaluationExample]) -> list[str]:
    problems: list[str] = []
    settings = get_settings()
    by_id = {r.ticket.ticket_id: r for r in history}
    families = {r.labels.issue_family_id for r in history}
    ids = Counter(e.example_id for e in examples)
    problems += [f"duplicate example_id {eid}" for eid, n in ids.items() if n > 1]

    for e in examples:
        eid = e.example_id
        if e.ticket.ticket_id and e.ticket.ticket_id in by_id:
            problems.append(f"{eid}: ticket_id {e.ticket.ticket_id} collides with a history ticket")
        if e.gold_category and not settings.taxonomy.is_valid(e.gold_category, e.gold_subcategory):
            problems.append(f"{eid}: gold category/subcategory not in taxonomy")
        if e.gold_issue_family_id and e.gold_issue_family_id not in families:
            problems.append(f"{eid}: gold_issue_family_id {e.gold_issue_family_id} has no history tickets")
        if e.gold_duplicate_of:
            target = by_id.get(e.gold_duplicate_of)
            if target is None or target.ticket.status not in ACTIVE_STATUSES:
                problems.append(f"{eid}: gold_duplicate_of must reference an open history ticket")
        if e.gold_impact and e.gold_urgency and e.gold_category:
            expected = calculate_priority(e.gold_impact, e.gold_urgency, category=e.gold_category,
                                          subcategory=e.gold_subcategory, environment=e.ticket.environment,
                                          completeness=Completeness.COMPLETE).priority
            if e.gold_priority != expected:
                problems.append(f"{eid}: gold_priority does not match the priority matrix")
        if mask_pii(f"{e.ticket.title} {e.ticket.description}")[1]:
            problems.append(f"{eid}: contains an e-mail, phone or IP pattern")

    # leakage: exact or near-exact evaluation text inside history
    history_desc = [(r.ticket.ticket_id, _normalise(r.ticket.description), _shingles(r.ticket.description))
                    for r in history]
    exact = {norm: tid for tid, norm, _ in history_desc}
    for e in examples:
        norm = _normalise(e.ticket.description)
        if norm in exact:
            problems.append(f"{e.example_id}: description is an exact copy of history ticket {exact[norm]}")
            continue
        sh = _shingles(e.ticket.description)
        for tid, _, hsh in history_desc:
            score = _jaccard(sh, hsh)
            if score >= NEAR_DUPLICATE_JACCARD:
                problems.append(f"{e.example_id}: near-duplicate of history ticket {tid} (Jaccard {score:.2f})")
                break

    # dev and test must not share wording
    dev = {_normalise(e.ticket.description) for e in examples if e.split == "dev"}
    problems += [f"{e.example_id}: same description as a dev example" for e in examples
                 if e.split == "test" and _normalise(e.ticket.description) in dev]
    return problems


def validate_dataset(
    history: list[LabelledHistoricalTicket], examples: list[EvaluationExample]
) -> list[str]:
    """Return a list of human-readable problems (empty list = valid). Never mutates input."""
    problems: list[str] = []
    leaked = [f for f in EVAL_ONLY_FIELDS if f in HistoricalTicket.model_fields]
    if leaked:
        problems.append(f"runtime HistoricalTicket exposes evaluation-only fields: {leaked}")
    if len(history) < 1000:
        problems.append(f"history has only {len(history)} tickets (need > 1000)")
    problems += _check_history(history)
    problems += _check_examples(history, examples)
    return problems


def summarize(history: list[LabelledHistoricalTicket], examples: list[EvaluationExample]) -> dict:
    return {
        "history": len(history),
        "resolved": sum(r.ticket.is_resolved for r in history),
        "open": sum(not r.ticket.is_resolved for r in history),
        "restricted": sum(r.ticket.sensitivity == Sensitivity.RESTRICTED for r in history),
        "issue_families": len({r.labels.issue_family_id for r in history}),
        "subcategories": len({(r.ticket.category, r.ticket.subcategory) for r in history}),
        "examples": dict(Counter(e.split for e in examples)),
    }


def load_all(dataset_dir: Path | None = None) -> tuple[list[LabelledHistoricalTicket], list[EvaluationExample]]:
    root = Path(dataset_dir) if dataset_dir else get_settings().dataset_dir
    history = load_history(root / "history.jsonl")
    examples = [e for name in ("dev", "test", "special") for e in load_examples(root / f"{name}.jsonl")]
    return history, examples


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate the ResolveIQ dataset.")
    parser.add_argument("--dataset-dir", type=Path, default=None)
    args = parser.parse_args()
    history, examples = load_all(args.dataset_dir)
    problems = validate_dataset(history, examples)
    print(json.dumps(summarize(history, examples), indent=2))
    if problems:
        print(f"{len(problems)} problem(s):")
        for p in problems[:50]:
            print(" -", p)
        raise SystemExit(1)
    print("Dataset valid: 0 problems.")


if __name__ == "__main__":
    main()

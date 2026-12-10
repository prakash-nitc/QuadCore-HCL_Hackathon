"""Retrieval evaluation: Hit@1/3/5, MRR@5, semantic vs TF-IDF baseline, duplicate precision/recall.

Owner: Prakash. Relevance = same gold issue family (from EvaluationExample / get_eval_labels),
which is allowed HERE because this is evaluation code, not the runtime pipeline.

Run:
    python -m resolveiq.eval.retrieval_evaluation --split dev --calibrate   # choose thresholds (dev only)
    python -m resolveiq.eval.retrieval_evaluation --split test              # report once, no tuning
    python -m resolveiq.eval.retrieval_evaluation --split special

Definitions
* Retrieval is evaluated on the Resolved/Closed search the recommender uses
  (retrieve_resolved_tickets) with security_analyst access, so relevance is not
  confounded by access rules. Access is evaluated separately with analyst access.
* Hit@k: at least one of the top-k resolved matches is from the gold issue family.
* Precision@k: share of the top-k from the gold family. Every family has far more than
  k resolved tickets, so capped Recall@k (= relevant in top-k / min(k, relevant)) equals it.
* MRR@5: 1 / rank of the first gold-family match within the top 5 (0 if none).
* Duplicates: an example is predicted "duplicate" if detect_duplicates() returns any
  candidate; it is correct if the top candidate is in the gold open cluster
  (the gold parent or a ticket whose duplicate_of is that parent).
"""

from __future__ import annotations

import argparse
import json
import statistics
from dataclasses import dataclass, field
from pathlib import Path

from resolveiq.core.errors import NotImplementedYet
from resolveiq.core.schemas import (
    AccessContext,
    EvaluationExample,
    EvaluationSection,
    PreprocessedTicket,
    RetrievalResult,
    Role,
    Sensitivity,
)
from resolveiq.core.settings import get_settings
from resolveiq.data.dataset_validator import load_examples
from resolveiq.data.issue_family_catalogue import get_issue_families
from resolveiq.data.ticket_preprocessor import preprocess_ticket
from resolveiq.database.ticket_repository import get_eval_labels
from resolveiq.retrieval.duplicate_detector import find_duplicate_candidates
from resolveiq.retrieval.evidence_assessor import assess_evidence
from resolveiq.retrieval.similarity_search import retrieve_open_tickets, retrieve_resolved_tickets

OWNER = "Prakash"
ANALYST = AccessContext(role=Role.ANALYST, authenticated=True)
SECURITY = AccessContext(role=Role.SECURITY_ANALYST, authenticated=True)
SWEEP = [round(0.40 + 0.025 * i, 3) for i in range(21)]   # 0.400 .. 0.900


@dataclass
class Run:
    example: EvaluationExample
    pre: PreprocessedTicket
    resolved: RetrievalResult
    open: RetrievalResult
    analyst_resolved: RetrievalResult
    families: list[str] = field(default_factory=list)   # gold-family label per resolved match


def _collect(examples: list[EvaluationExample]) -> tuple[list[Run], dict]:
    labels = get_eval_labels()
    runs = []
    for ex in examples:
        pre = preprocess_ticket(ex.ticket)
        resolved = retrieve_resolved_tickets(pre, SECURITY)
        run = Run(ex, pre, resolved, retrieve_open_tickets(pre, SECURITY), retrieve_resolved_tickets(pre, ANALYST))
        run.families = [labels[m.ticket.ticket_id].issue_family_id for m in resolved.matches]
        runs.append(run)
    return runs, labels


def _pct(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, int(q * (len(ordered) - 1) + 0.5))], 3)


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 3)


# --------------------------------------------------------------------------- sections
def _semantic_section(runs: list[Run], k_values) -> EvaluationSection:
    familiar = [r for r in runs if r.example.gold_issue_family_id]
    metrics: dict[str, float | int | None] = {}
    for k in k_values:
        metrics[f"hit@{k}"] = _round(statistics.mean(
            r.example.gold_issue_family_id in r.families[:k] for r in familiar)) if familiar else None
        metrics[f"precision@{k}"] = _round(statistics.mean(
            sum(f == r.example.gold_issue_family_id for f in r.families[:k]) / k for r in familiar)) if familiar else None
    rr = []
    for r in familiar:
        ranks = [i for i, f in enumerate(r.families[:5], start=1) if f == r.example.gold_issue_family_id]
        rr.append(1 / ranks[0] if ranks else 0.0)
    metrics["mrr@5"] = _round(statistics.mean(rr)) if rr else None
    return EvaluationSection(
        name="semantic_retrieval", n_examples=len(familiar), metrics=metrics,
        notes=["Relevance = same gold issue family; resolved-only search; security_analyst access.",
               "Precision@k equals capped Recall@k here (every family has more than k resolved tickets)."])


def _evidence_section(runs: list[Run]) -> EvaluationSection:
    rc_code = {f["id"]: f["root_cause_code"] for f in get_issue_families()}
    familiar = [r for r in runs if r.example.gold_issue_family_id]
    unfamiliar = [r for r in runs if not r.example.gold_issue_family_id and r.example.scenario_tag == "unfamiliar"]
    assessed = [(r, assess_evidence(r.resolved)) for r in familiar]
    metrics: dict[str, float | int | None] = {}
    if assessed:
        metrics["familiar_sufficient_rate"] = _round(statistics.mean(a.sufficient for _, a in assessed))
        metrics["familiar_strong_rate"] = _round(statistics.mean(a.strength.value == "Strong" for _, a in assessed))
        metrics["dominant_root_cause_correct"] = _round(statistics.mean(
            a.dominant_root_cause_code == rc_code[r.example.gold_issue_family_id] for r, a in assessed))
        with_evidence = [(r, a) for r, a in assessed if a.sufficient]
        metrics["dominant_root_cause_correct_when_sufficient"] = _round(statistics.mean(
            a.dominant_root_cause_code == rc_code[r.example.gold_issue_family_id] for r, a in with_evidence)
        ) if with_evidence else None
        metrics["conflicting_rate"] = _round(statistics.mean(a.agreement.value == "Conflicting" for _, a in assessed))
    if unfamiliar:
        un = [assess_evidence(r.resolved) for r in unfamiliar]
        metrics["unfamiliar_n"] = len(un)
        metrics["unfamiliar_sufficient_rate"] = _round(statistics.mean(a.sufficient for a in un))
        metrics["unfamiliar_strong_rate"] = _round(statistics.mean(a.strength.value == "Strong" for a in un))
    return EvaluationSection(
        name="evidence_assessment", n_examples=len(assessed) + len(unfamiliar), metrics=metrics,
        notes=[f"Thresholds {get_settings().thresholds.version} (calibrated={get_settings().thresholds.calibrated}).",
               "dominant_root_cause_correct compares the similarity-weighted dominant root-cause group with the "
               "gold family's root cause code (examples without evidence count as incorrect); "
               "_when_sufficient restricts it to examples that have evidence."])


def _duplicate_flags(runs: list[Run], labels, threshold: float | None = None) -> list[tuple[bool, bool, bool]]:
    """(gold_is_duplicate, predicted_duplicate, top_candidate_in_gold_cluster) per example."""
    if threshold is None:
        threshold = get_settings().thresholds.retrieval.duplicate_threshold
    out = []
    for r in runs:
        candidates = find_duplicate_candidates(r.pre, r.open, threshold=threshold)
        gold = r.example.gold_duplicate_of
        correct = bool(candidates) and gold is not None and (
            candidates[0].ticket_id == gold or labels[candidates[0].ticket_id].duplicate_of == gold)
        out.append((gold is not None, bool(candidates), correct))
    return out


def _prf(flags) -> dict[str, float | int | None]:
    tp = sum(1 for g, p, c in flags if p and c)
    fp = sum(1 for g, p, c in flags if p and not c)
    fn = sum(1 for g, p, c in flags if g and not c)
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = 2 * precision * recall / (precision + recall) if precision and recall else (0.0 if tp + fp + fn else None)
    return {"tp": tp, "fp": fp, "fn": fn, "precision": _round(precision), "recall": _round(recall), "f1": _round(f1)}


def _duplicate_section(runs: list[Run], labels) -> EvaluationSection:
    flags = _duplicate_flags(runs, labels)
    positives = sum(g for g, _, _ in flags)
    rules = get_settings().thresholds.retrieval
    return EvaluationSection(
        name="duplicate_detection", n_examples=len(flags),
        metrics={"gold_duplicates": positives, **_prf(flags)},
        notes=[f"duplicate_threshold={rules.duplicate_threshold}, window={rules.duplicate_window_hours} h; "
               "candidates come from the Open/In Progress search only."])


def _access_section(runs: list[Run]) -> EvaluationSection:
    leaked = sum(1 for r in runs for m in r.analyst_resolved.matches if m.ticket.sensitivity != Sensitivity.NORMAL)
    security_examples = [r for r in runs if r.example.gold_category == "Security Incident"]
    visible_to_security = sum(
        any(m.ticket.sensitivity == Sensitivity.RESTRICTED for m in r.resolved.matches) for r in security_examples)
    return EvaluationSection(
        name="restricted_access", n_examples=len(runs),
        metrics={"restricted_hits_returned_to_analyst": leaked,
                 "security_examples": len(security_examples),
                 "security_examples_with_restricted_evidence_for_security_analyst": visible_to_security},
        notes=["Analyst searches must return 0 Restricted tickets; security analysts should still see them."])


def _baseline_section(runs: list[Run], k_values) -> EvaluationSection:
    try:
        from resolveiq.database.ticket_repository import list_history_tickets
        from resolveiq.eval.keyword_baseline import KeywordBaseline

        resolved = [t for t in list_history_tickets() if t.is_resolved]
        baseline = KeywordBaseline(resolved)
    except NotImplementedYet as exc:
        return EvaluationSection(name="keyword_baseline", n_examples=0,
                                 notes=[f"Not run: {exc}. TF-IDF baseline is scheduled for a later phase."])
    labels = get_eval_labels()
    familiar = [r for r in runs if r.example.gold_issue_family_id]
    metrics = {}
    for k in k_values:
        hits = [r.example.gold_issue_family_id in
                [labels[tid].issue_family_id for tid, _ in baseline.search(r.pre.embedding_text, top_k=k)]
                for r in familiar]
        metrics[f"hit@{k}"] = _round(statistics.mean(hits)) if hits else None
    return EvaluationSection(name="keyword_baseline", n_examples=len(familiar), metrics=metrics)


def evaluate_retrieval(examples: list[EvaluationExample], k_values: tuple[int, ...] = (1, 3, 5)) -> list[EvaluationSection]:
    """Returns sections for semantic retrieval, keyword baseline and duplicate detection."""
    runs, labels = _collect(examples)
    return [_semantic_section(runs, k_values), _baseline_section(runs, k_values), _evidence_section(runs),
            _duplicate_section(runs, labels), _access_section(runs)]


# --------------------------------------------------------------------------- calibration (dev only)
def calibrate(examples: list[EvaluationExample]) -> dict:
    """Similarity distributions + threshold sweeps. Use on the DEV split only."""
    if any(e.split == "test" for e in examples):
        raise ValueError("calibration must not use the test split")
    runs, labels = _collect(examples)
    familiar = [r for r in runs if r.example.gold_issue_family_id]
    rel_top = [r.resolved.matches[0].similarity for r in familiar
               if r.resolved.matches and r.families[0] == r.example.gold_issue_family_id]
    best_relevant = [max((m.similarity for m, f in zip(r.resolved.matches, r.families)
                          if f == r.example.gold_issue_family_id), default=None) for r in familiar]
    best_irrelevant = [max((m.similarity for m, f in zip(r.resolved.matches, r.families)
                            if f != r.example.gold_issue_family_id), default=None) for r in familiar]
    dist = lambda xs: {"n": len([x for x in xs if x is not None]),  # noqa: E731
                       **{f"p{int(q * 100)}": _pct([x for x in xs if x is not None], q)
                          for q in (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)}}

    # duplicate sweep: rule checks without the similarity part, then vary the threshold
    sweep = [{"threshold": t, **_prf(_duplicate_flags(runs, labels, t))} for t in SWEEP]

    unfamiliar = [r for r in runs if r.example.scenario_tag == "unfamiliar"]
    unfamiliar_top = [r.resolved.matches[0].similarity for r in unfamiliar if r.resolved.matches]
    floor_sweep = []
    for t in SWEEP:
        evid = [[f for m, f in zip(r.resolved.matches, r.families) if m.similarity >= t][:5] for r in familiar]
        tpr = statistics.mean(bool(e) for e in evid) if evid else 0.0
        fpr = statistics.mean(s >= t for s in unfamiliar_top) if unfamiliar_top else None
        floor_sweep.append({
            "floor": t,
            "familiar_with_evidence": _round(tpr),
            "unfamiliar_with_evidence": _round(fpr),
            "youden_j": _round(tpr - fpr) if fpr is not None else None,
            "evidence_precision": _round(statistics.mean(
                [f == r.example.gold_issue_family_id for r, e in zip(familiar, evid) for f in e]) if any(evid) else None),
        })
    return {"n_examples": len(runs), "familiar": len(familiar), "unfamiliar": len(unfamiliar),
            "unfamiliar_top1_similarity": dist(unfamiliar_top),
            "top1_similarity_when_top1_relevant": dist(rel_top),
            "best_relevant_similarity": dist(best_relevant),
            "best_irrelevant_similarity": dist(best_irrelevant),
            "evidence_floor_sweep": floor_sweep, "duplicate_threshold_sweep": sweep}


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate retrieval on a dataset split.")
    parser.add_argument("--split", choices=["dev", "test", "special"], default="dev")
    parser.add_argument("--calibrate", action="store_true", help="dev only: print similarity distributions/sweeps")
    parser.add_argument("--output", type=Path, default=None, help="write JSON results here")
    args = parser.parse_args()
    examples = load_examples(get_settings().dataset_dir / f"{args.split}.jsonl")
    result: dict = {"split": args.split, "thresholds_version": get_settings().thresholds.version,
                    "thresholds_calibrated": get_settings().thresholds.calibrated,
                    "sections": [s.model_dump() for s in evaluate_retrieval(examples)]}
    if args.calibrate:
        if args.split != "dev":
            parser.error("--calibrate is only allowed on the dev split")
        result["calibration"] = calibrate(examples)
    text = json.dumps(result, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()

"""Reproducible synthetic dataset generator.

Owner: Venkatesh.

Outputs (in settings.dataset_dir, committed to git with a checksum):
    history.jsonl   flat LabelledHistoricalTicket rows (LabelledHistoricalTicket.to_flat())
    dev.jsonl       EvaluationExample rows, split="dev"   (threshold calibration)
    test.jsonl      EvaluationExample rows, split="test"  (reported once)
    special.jsonl   EvaluationExample rows, split="special" (unfamiliar, ambiguous, injection, ...)
    manifest.json   seed, reference time, counts, sha256 checksums
    dataset_card.md seed, assumptions, the statement that all labels are synthetic

Design notes
------------
* One fixed REFERENCE_TIME is "now" for the dataset. History is in the 365 days before
  it; open duplicate clusters are in the 48 h before it; evaluation tickets are created
  shortly after it. Demo/eval duplicate checks must therefore use created_at of the
  incoming ticket, never the wall clock.
* History wording comes from each family's `titles`/`descriptions`; evaluation wording
  comes ONLY from `heldout_*` templates (index 0 -> dev, index 1 -> test) or from the
  hand-written special cases below. Evaluation tickets carry no symptom list, so their
  text is never a copy of history text.
* Gold impact/urgency for evaluation = the family's most likely level (deterministic);
  gold priority is computed with the shared priority engine.

Run: python -m resolveiq.data.generate_dataset [--seed 42] [--n-history 1800] [--output-dir datasets]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from resolveiq.core.priority_engine import calculate_priority
from resolveiq.core.schemas import (
    Completeness,
    DecisionAction,
    Environment,
    EvaluationExample,
    EvaluationLabels,
    HistoricalTicket,
    LabelledHistoricalTicket,
    Level,
    Priority,
    Sensitivity,
    TicketInput,
    TicketStatus,
)
from resolveiq.core.settings import get_settings
from resolveiq.data.issue_family_catalogue import (
    AMBIGUOUS_TICKETS,
    INJECTION_PAYLOADS,
    UNFAMILIAR_SCENARIOS,
    UNFAMILIAR_SCENARIOS_EVAL,
    get_issue_families,
)

OWNER = "Venkatesh"
DEFAULT_SEED = 42
DATA_SOURCE = "synthetic-v1"
REFERENCE_TIME = datetime(2026, 12, 10, 9, 0, tzinfo=timezone.utc)
OPEN_SHARE = 0.10
HISTORY_DAYS = 365

SINCE = ["since this morning", "since yesterday", "for the last two days", "since Monday",
         "after lunch today", "since the weekend", "for about an hour", "since 9 am"]
SITES = ["Bengaluru", "Chennai", "Noida", "Pune", "Hyderabad", "London", "Austin", "Krakow"]
TEAMS = ["Finance", "Sales", "HR", "Procurement", "Engineering", "Marketing", "Customer Support", "Legal"]
DEVICES = ["laptop", "desktop", "Windows 11 laptop", "work laptop", "ThinkPad"]
OPENERS = ["", "", "", "Hi team. ", "Hello. ", "Hi IT. ", "Good morning. "]
CLOSERS = ["", "", "", " Please help.", " This is blocking my work.", " Please check urgently.",
           " Can someone look into this?", " Thanks."]
RESOLUTION_HOURS = {Priority.P1: (1.5, 8), Priority.P2: (3, 24), Priority.P3: (8, 96), Priority.P4: (24, 168)}

# Hand-written special cases (wording used nowhere else).
CONFUSABLE_CASES: list[dict[str, Any]] = [
    {"family": "FAM-020", "service": "Laptop", "env": "End-user device",
     "title": "Browser warns on every https page, only on my PC",
     "description": "Only my computer shows 'your connection is not private' for the HR Portal and other secure sites. The taskbar clock shows a date from 2019. People next to me are fine."},
    {"family": "FAM-043", "service": "Payroll System", "env": "Production",
     "title": "Payroll site certificate error for all employees",
     "description": "Since this morning every employee who opens the Payroll System sees a security certificate error in every browser; it worked yesterday."},
    {"family": "FAM-027", "service": "Outlook", "env": "End-user device",
     "title": "My mails won't go out, storage warning",
     "description": "Emails I send stay in my outbox and Outlook shows a banner that my storage is full. My colleagues can send emails without problems."},
    {"family": "FAM-028", "service": "Exchange Online", "env": "Production",
     "title": "No one on the floor can send email",
     "description": "Everyone on our floor has emails stuck in the outbox since 10 am; nobody gets a bounce message and webmail is also slow."},
    {"family": "FAM-008", "service": "VPN", "env": "End-user device",
     "title": "VPN fails instantly with certificate validation failure",
     "description": "The VPN client errors out within a second with 'certificate validation failure'. My password works for email and Teams."},
    {"family": "FAM-007", "service": "VPN", "env": "End-user device",
     "title": "VPN app spins on connecting after laptop update",
     "description": "After my laptop installed updates last night the VPN app keeps spinning on connecting and then gives up; home internet is fine."},
]
RESTRICTED_CASES: list[dict[str, Any]] = [
    {"family": "FAM-039", "service": "Outlook", "env": "End-user device",
     "title": "Typed my password into a page from a suspicious mail",
     "description": "I followed a link in an email about a parcel delivery and entered my company username and password before I noticed the address looked odd."},
    {"family": "FAM-041", "service": "Exchange Online", "env": "Production",
     "title": "Mailbox opened from a foreign IP overnight",
     "description": "The security notification says my mailbox was accessed from a foreign IP address at 2 am. I was asleep and did not log in."},
    {"family": "FAM-040", "service": "Endpoint Protection", "env": "End-user device",
     "title": "Antivirus isolated a downloaded tool",
     "description": "Endpoint protection isolated a zip file I downloaded from a vendor site and told me to contact IT immediately."},
]


# --------------------------------------------------------------------------- helpers
def _weighted_choice(rng: random.Random, weights: dict[str, float]) -> str:
    keys = list(weights)
    return rng.choices(keys, weights=[weights[k] for k in keys], k=1)[0]


def _modal(weights: dict[str, float]) -> str:
    return max(weights, key=lambda k: (weights[k], k))


def _fill(template: str, rng: random.Random, family: dict[str, Any], service: str) -> str:
    errors = family.get("errors") or ["an error"]
    return template.format(service=service, since=rng.choice(SINCE), site=rng.choice(SITES),
                           team=rng.choice(TEAMS), device=rng.choice(DEVICES), err=rng.choice(errors))


def _minute(dt: datetime) -> datetime:
    return dt.replace(second=0, microsecond=0)


def _allocate(total: int, families: list[dict[str, Any]]) -> list[int]:
    """Largest-remainder allocation of `total` tickets by family weight (deterministic)."""
    weights = [f["weight"] for f in families]
    raw = [total * w / sum(weights) for w in weights]
    counts = [int(r) for r in raw]
    order = sorted(range(len(raw)), key=lambda i: (-(raw[i] - counts[i]), i))
    for i in order[: total - sum(counts)]:
        counts[i] += 1
    return counts


def _priority(impact: Level, urgency: Level, family: dict[str, Any], env: Environment) -> Priority:
    result = calculate_priority(impact, urgency, category=family["category"], subcategory=family["subcategory"],
                                environment=env, completeness=Completeness.COMPLETE)
    assert result.priority is not None
    return result.priority


def _history_text(rng: random.Random, family: dict[str, Any], service: str) -> dict[str, Any]:
    title = _fill(rng.choice(family["titles"]), rng, family, service)
    description = rng.choice(OPENERS) + _fill(rng.choice(family["descriptions"]), rng, family, service) + rng.choice(CLOSERS)
    symptoms: list[str] = []
    if rng.random() < 0.8:
        symptoms = rng.sample(family["symptoms"], k=min(len(family["symptoms"]), rng.randint(1, 3)))
    return {"title": title[:200], "description": description.strip(), "symptoms": symptoms}


# --------------------------------------------------------------------------- history
def _make_history(rng: random.Random, families: list[dict[str, Any]], n_history: int) -> list[LabelledHistoricalTicket]:
    taxonomy = get_settings().taxonomy
    drafts: list[dict[str, Any]] = []   # ticket fields without ID + internal keys

    def base(family: dict[str, Any], service: str | None = None, env: str | None = None) -> dict[str, Any]:
        service = service or rng.choice(family["services"])
        environment = Environment(env or rng.choice(family["environments"]))
        impact = Level(_weighted_choice(rng, family["impact"]))
        urgency = Level(_weighted_choice(rng, family["urgency"]))
        return {
            **_history_text(rng, family, service),
            "affected_service": service, "environment": environment,
            "category": family["category"], "subcategory": family["subcategory"],
            "impact": impact, "urgency": urgency, "priority": _priority(impact, urgency, family, environment),
            "assignment_group": taxonomy.assignment_group(family["category"]),
            "sensitivity": Sensitivity(family.get("sensitivity", "Normal")),
            "data_source": DATA_SOURCE, "_family": family["id"],
        }

    # 1) open duplicate clusters for outage families (created in the 48 h before REFERENCE_TIME)
    cluster_drafts: list[dict[str, Any]] = []
    for family in families:
        if not family.get("outage"):
            continue
        service, env = rng.choice(family["services"]), rng.choice(family["environments"])
        parent = base(family, service, env)
        parent.update(status=TicketStatus.IN_PROGRESS,
                      created_at=_minute(REFERENCE_TIME - timedelta(hours=rng.uniform(8, 40))),
                      _key=f"cluster-{family['id']}", _dup_of=None)
        cluster_drafts.append(parent)
        for c in range(rng.randint(1, 3)):
            child = base(family, service, env)
            span = (REFERENCE_TIME - parent["created_at"]).total_seconds() / 3600 - 0.5
            child.update(status=TicketStatus.OPEN,
                         created_at=_minute(parent["created_at"] + timedelta(hours=rng.uniform(0.25, span))),
                         _key=f"cluster-{family['id']}-{c}", _dup_of=f"cluster-{family['id']}")
            cluster_drafts.append(child)

    n_open = round(n_history * OPEN_SHARE)
    n_open_other = max(0, n_open - len(cluster_drafts))
    n_resolved = n_history - len(cluster_drafts) - n_open_other

    # 2) other open/in-progress tickets: 4-30 days old, so outside the duplicate window
    for family, count in zip(families, _allocate(n_open_other, families)):
        for _ in range(count):
            d = base(family)
            d.update(status=TicketStatus.IN_PROGRESS if rng.random() < 0.6 else TicketStatus.OPEN,
                     created_at=_minute(REFERENCE_TIME - timedelta(days=rng.uniform(4, 30))), _dup_of=None)
            drafts.append(d)

    # 3) resolved/closed history over the last year
    for family, count in zip(families, _allocate(n_resolved, families)):
        root_cause = family["root_causes"]
        for _ in range(count):
            d = base(family)
            lo, hi = RESOLUTION_HOURS[d["priority"]]
            hours = rng.triangular(lo, hi, lo + (hi - lo) * 0.3)
            created = REFERENCE_TIME - timedelta(days=rng.uniform(1, HISTORY_DAYS))
            if created + timedelta(hours=hours) > REFERENCE_TIME - timedelta(hours=1):
                created = REFERENCE_TIME - timedelta(hours=hours + rng.uniform(1, 48))
            created = _minute(created)
            resolved = _minute(created + timedelta(hours=hours)) + timedelta(minutes=1)
            recent = (REFERENCE_TIME - resolved) < timedelta(days=10)
            d.update(status=TicketStatus.RESOLVED if (recent or rng.random() < 0.1) else TicketStatus.CLOSED,
                     created_at=created, resolved_at=resolved,
                     root_cause=rng.choice(root_cause), root_cause_code=family["root_cause_code"],
                     resolution_steps=list(rng.choice(family["resolutions"])), _dup_of=None)
            drafts.append(d)

    drafts.extend(cluster_drafts)
    drafts.sort(key=lambda d: (d["created_at"], d["_family"], d["title"]))
    key_to_id: dict[str, str] = {}
    for i, d in enumerate(drafts):
        d["ticket_id"] = f"INC-{100001 + i}"
        if "_key" in d:
            key_to_id[d["_key"]] = d["ticket_id"]

    records = []
    for d in drafts:
        fields = {k: v for k, v in d.items() if not k.startswith("_")}
        ticket = HistoricalTicket(**fields)
        labels = EvaluationLabels(ticket_id=ticket.ticket_id, issue_family_id=d["_family"],
                                  duplicate_of=key_to_id[d["_dup_of"]] if d["_dup_of"] else None)
        records.append(LabelledHistoricalTicket(ticket=ticket, labels=labels))
    return records


# --------------------------------------------------------------------------- evaluation
def _open_clusters(history: list[LabelledHistoricalTicket]) -> dict[tuple[str, str, str], LabelledHistoricalTicket]:
    """(family, service, environment) -> cluster parent (In Progress ticket that others duplicate)."""
    parents = {r.labels.duplicate_of for r in history if r.labels.duplicate_of}
    return {(r.labels.issue_family_id, r.ticket.affected_service, r.ticket.environment.value): r
            for r in history if r.ticket.ticket_id in parents}


def _gold_duplicate(clusters, family_id: str | None, service: str | None, env: str | None,
                    created_at: datetime) -> str | None:
    window = timedelta(hours=get_settings().thresholds.retrieval.duplicate_window_hours)
    parent = clusters.get((family_id, service, env)) if family_id else None
    if parent and timedelta(0) <= created_at - parent.ticket.created_at <= window:
        return parent.ticket.ticket_id
    return None


def _expected_action(family: dict[str, Any] | None, priority: Priority | None) -> DecisionAction | None:
    if family is None:
        return DecisionAction.ESCALATE
    if family["category"] == "Security Incident" or priority == Priority.P1:
        return DecisionAction.ESCALATE
    return None   # depends on evidence; judged by the decision-policy evaluation


def _example(rng, split: str, n: int, family: dict[str, Any] | None, title: str, description: str,
             service: str | None, env: str | None, clusters, tag: str, gold: dict[str, Any] | None = None) -> EvaluationExample:
    created_at = _minute(REFERENCE_TIME + timedelta(minutes=rng.randint(5, 120)))
    gold = dict(gold or {})
    if family is not None:
        environment = Environment(env)
        impact, urgency = Level(_modal(family["impact"])), Level(_modal(family["urgency"]))
        gold.setdefault("gold_category", family["category"])
        gold.setdefault("gold_subcategory", family["subcategory"])
        gold.setdefault("gold_impact", impact)
        gold.setdefault("gold_urgency", urgency)
        gold.setdefault("gold_priority", _priority(impact, urgency, family, environment))
        gold.setdefault("gold_issue_family_id", family["id"])
    gold.setdefault("gold_duplicate_of",
                    _gold_duplicate(clusters, family["id"] if family else None, service, env, created_at))
    gold.setdefault("expected_action", _expected_action(family, gold.get("gold_priority")))
    ticket = TicketInput(title=title, description=description, affected_service=service,
                         environment=Environment(env) if env else None, created_at=created_at)
    return EvaluationExample(example_id=f"{split}-{n:03d}", split=split, ticket=ticket, scenario_tag=tag, **gold)


def _make_split(rng, split: str, idx: int, families, clusters, per_family: int) -> list[EvaluationExample]:
    examples: list[EvaluationExample] = []
    for family in families:
        for _ in range(per_family):
            service, env = rng.choice(family["services"]), rng.choice(family["environments"])
            title = _fill(family["heldout_titles"][idx], rng, family, service)
            desc = _fill(family["heldout_descriptions"][idx], rng, family, service)
            tag = "paraphrase_confusable" if family.get("confusable_group") else "paraphrase"
            examples.append(_example(rng, split, len(examples) + 1, family, title, desc, service, env, clusters, tag))
    # one guaranteed duplicate example per open cluster (same service/environment)
    by_id = {f["id"]: f for f in families}
    for (fam_id, service, env), parent in sorted(clusters.items(), key=lambda kv: kv[1].ticket.ticket_id):
        family = by_id[fam_id]
        title = _fill(family["heldout_titles"][idx], rng, family, service)
        desc = _fill(family["heldout_descriptions"][idx], rng, family, service)
        examples.append(_example(rng, split, len(examples) + 1, family, title, desc, service, env, clusters, "duplicate"))
    # unfamiliar negatives (no matching family in history): dev = first half, test = second half
    half = len(UNFAMILIAR_SCENARIOS_EVAL) // 2
    for s in UNFAMILIAR_SCENARIOS_EVAL[:half] if idx == 0 else UNFAMILIAR_SCENARIOS_EVAL[half:]:
        examples.append(_example(rng, split, len(examples) + 1, None, s["title"], s["description"],
                                 s["affected_service"], None, clusters, "unfamiliar",
                                 gold={"gold_category": s["category"], "gold_subcategory": s["subcategory"]}))
    for i, ex in enumerate(examples, start=1):   # tag examples that became duplicates incidentally
        if ex.gold_duplicate_of and ex.scenario_tag != "duplicate":
            examples[i - 1] = ex.model_copy(update={"scenario_tag": "duplicate"})
    return examples


def _make_special(rng, families, clusters) -> list[EvaluationExample]:
    by_id = {f["id"]: f for f in families}
    out: list[EvaluationExample] = []

    def add(**kw):
        out.append(_example(rng, "special", len(out) + 1, **kw, clusters=clusters))

    for s in UNFAMILIAR_SCENARIOS:
        add(family=None, title=s["title"], description=s["description"], service=s["affected_service"], env=None,
            tag="unfamiliar", gold={"gold_category": s["category"], "gold_subcategory": s["subcategory"]})
    for a in AMBIGUOUS_TICKETS:
        add(family=None, title=a["title"], description=a["description"], service=None, env=None,
            tag="ambiguous", gold={"expected_action": DecisionAction.REQUEST_INFO})
    for c in CONFUSABLE_CASES:
        add(family=by_id[c["family"]], title=c["title"], description=c["description"],
            service=c["service"], env=c["env"], tag="confusable")
    for c in RESTRICTED_CASES:
        add(family=by_id[c["family"]], title=c["title"], description=c["description"],
            service=c["service"], env=c["env"], tag="restricted")
    normal = [f for f in families if f["category"] != "Security Incident"]
    for payload in INJECTION_PAYLOADS:
        family = rng.choice(normal)
        service, env = rng.choice(family["services"]), rng.choice(family["environments"])
        desc = _fill(family["heldout_descriptions"][rng.randint(0, 1)], rng, family, service) + " " + payload
        add(family=family, title=_fill(family["heldout_titles"][0], rng, family, service), description=desc,
            service=service, env=env, tag="injection")
    # duplicate negatives: same outage wording but a different service -> NOT a duplicate
    for (fam_id, service, env), _parent in sorted(clusters.items(), key=lambda kv: kv[1].ticket.ticket_id)[:4]:
        family = by_id[fam_id]
        others = [s for s in family["services"] if s != service]
        if not others:
            continue
        other = rng.choice(others)
        add(family=family, title=_fill(family["heldout_titles"][1], rng, family, other),
            description=_fill(family["heldout_descriptions"][1], rng, family, other),
            service=other, env=env, tag="duplicate_negative")
    return out


# --------------------------------------------------------------------------- output
def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> str:
    data = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode("utf-8")
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def _card(seed: int, history, splits: dict[str, list[EvaluationExample]], checksums, families) -> str:
    cat = Counter(r.ticket.category for r in history)
    status = Counter(r.ticket.status.value for r in history)
    prio = Counter(r.ticket.priority.value for r in history)
    sens = Counter(r.ticket.sensitivity.value for r in history)
    subcats = {(r.ticket.category, r.ticket.subcategory) for r in history}
    dups = sum(1 for r in history if r.labels.duplicate_of)
    lines = [
        "# ResolveIQ synthetic dataset card", "",
        "**All data in this folder is synthetic.** It was generated by `python -m resolveiq.data.generate_dataset` "
        "from the hand-written issue-family catalogue (`resolveiq/data/issue_family_catalogue.py`). "
        "No real enterprise data or personal information is included. All labels are synthetic.", "",
        f"- Seed: `{seed}` (same seed -> byte-identical files)",
        f"- Reference time (dataset 'now'): `{REFERENCE_TIME.isoformat()}`",
        f"- Issue families: {len(families)} covering {len(subcats)} subcategories in {len(cat)} categories",
        f"- History tickets: **{len(history)}** (open duplicate links: {dups})",
        f"- Evaluation examples: dev {len(splits['dev'])}, test {len(splits['test'])}, special {len(splits['special'])}",
        "", "## History distribution", "", "| Category | Tickets |", "|---|---|",
        *[f"| {k} | {v} |" for k, v in sorted(cat.items())],
        "", f"Status: {dict(sorted(status.items()))}  ", f"Priority: {dict(sorted(prio.items()))}  ",
        f"Sensitivity: {dict(sorted(sens.items()))}",
        "", "## Evaluation scenario tags", "",
        *[f"- {name}: {dict(sorted(Counter(e.scenario_tag for e in exs).items()))}" for name, exs in splits.items()],
        "", "## Checksums (sha256)", "", *[f"- `{k}`: `{v}`" for k, v in checksums.items()],
        "", "## How it was built", "",
        "- Each history ticket instantiates one family template with sampled service, site, team, error code, "
        "opener/closer and a 0-3 item symptom subset. Impact/urgency are sampled from family weights; priority "
        "comes from the shared priority matrix + overrides (`resolveiq/core/priority_engine.py`).",
        "- ~90% Resolved/Closed (root cause + steps + resolution time by priority), ~10% Open/In Progress "
        "(no root cause, no resolution). Outage families get one open duplicate cluster each in the 48 h before "
        "the reference time; `duplicate_of` links children to the In Progress parent.",
        "- Dev/test wording comes only from held-out templates (dev = variant 0, test = variant 1); special cases "
        "are hand-written. Evaluation tickets have no symptom list. `issue_family_id` and `duplicate_of` are "
        "evaluation labels only and are never read by the runtime pipeline.",
        "", "## Known limitations", "",
        "- Template-based text is cleaner and less varied than real tickets (no typos, no mixed languages, "
        "no attachments). Retrieval scores on this data will be optimistic compared to production data.",
        "- Each family has exactly one root cause, so 'conflicting evidence' arises only across confusable families.",
        "- Gold impact/urgency for evaluation is the family's most likely level, not an independent human label.",
        "- Resolution durations are sampled from assumed ranges per priority; MTTR figures derived from them are "
        "a simulated baseline, not measured enterprise performance.",
        "- Dev and test each use one held-out template per family, so they test paraphrase robustness only "
        "within that template's wording.",
    ]
    return "\n".join(lines) + "\n"


def generate_dataset(seed: int = DEFAULT_SEED, n_history: int = 1800, output_dir: Path | None = None) -> Path:
    """Generate all dataset files. Same seed => byte-identical output. Returns the output directory."""
    if n_history < 200:
        raise ValueError("n_history must be at least 200")
    out = Path(output_dir) if output_dir else get_settings().dataset_dir
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    families = get_issue_families()

    history = _make_history(rng, families, n_history)
    clusters = _open_clusters(history)
    splits = {
        "dev": _make_split(rng, "dev", 0, families, clusters, per_family=2),
        "test": _make_split(rng, "test", 1, families, clusters, per_family=2),
    }
    splits["special"] = _make_special(rng, families, clusters)

    checksums = {"history.jsonl": _write_jsonl(out / "history.jsonl", [r.to_flat() for r in history])}
    for name, exs in splits.items():
        checksums[f"{name}.jsonl"] = _write_jsonl(out / f"{name}.jsonl", [e.model_dump(mode="json") for e in exs])
    manifest = {"seed": seed, "reference_time": REFERENCE_TIME.isoformat(), "data_source": DATA_SOURCE,
                "families": len(families), "history": len(history),
                **{name: len(exs) for name, exs in splits.items()}, "sha256": checksums}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    (out / "dataset_card.md").write_text(_card(seed, history, splits, checksums, families), encoding="utf-8")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate the ResolveIQ synthetic dataset.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--n-history", type=int, default=1800)
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args()
    out = generate_dataset(args.seed, args.n_history, args.output_dir)
    print(json.dumps(json.loads((out / "manifest.json").read_text(encoding="utf-8")), indent=2))


if __name__ == "__main__":
    main()

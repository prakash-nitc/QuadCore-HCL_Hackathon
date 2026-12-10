"""Classification evaluation: accuracy, macro-F1, confusion pairs, priority accuracy,
P1/P2 under-prioritisation, Security recall, accuracy per confidence band, LLM vs neighbour vote.

Owner: Pranay.
"""

from __future__ import annotations

import statistics
from collections import Counter

from resolveiq.core.schemas import EvaluationExample, EvaluationSection
from resolveiq.eval.pipeline_runs import run_examples

OWNER = "Pranay"
_RANK = {"P1": 1, "P2": 2, "P3": 3, "P4": 4}


def _r(x):
    return None if x is None else round(x, 3)


def evaluate_classification(examples: list[EvaluationExample]) -> list[EvaluationSection]:
    from sklearn.metrics import f1_score

    labelled = [e for e in examples if e.gold_category]
    runs = run_examples(labelled)
    gold_cat, pred_cat, rows = [], [], []
    for e in labelled:
        a = runs[e.example_id]
        c = a.classification
        rows.append((e, a))
        gold_cat.append(e.gold_category)
        pred_cat.append(c.category if c else "NONE")

    n = len(rows)
    cat_ok = [e.gold_category == (a.classification.category if a.classification else None) for e, a in rows]
    sub_ok = [e.gold_subcategory == (a.classification.subcategory if a.classification else None) for e, a in rows]
    metrics = {
        "category_accuracy": _r(statistics.mean(cat_ok)) if n else None,
        "subcategory_accuracy": _r(statistics.mean(sub_ok)) if n else None,
        "category_macro_f1": _r(f1_score(gold_cat, pred_cat, average="macro", zero_division=0)) if n else None,
        "llm_failures_fallback_used": sum(1 for _, a in rows if a.classification and a.classification.source.value != "llm"),
        "no_classification": sum(1 for _, a in rows if a.classification is None),
    }
    confusions = Counter((e.gold_category, a.classification.category) for (e, a), ok in zip(rows, cat_ok)
                         if not ok and a.classification)
    notes = [f"Top confusions (gold -> predicted): " + ("; ".join(f"{g} -> {p} ({k})" for (g, p), k in
                                                                    confusions.most_common(5)) or "none")]

    # priority (only examples with a gold priority)
    pri = [(e, a) for e, a in rows if e.gold_priority]
    if pri:
        metrics["priority_n"] = len(pri)
        metrics["priority_accuracy"] = _r(statistics.mean(
            (a.priority.priority.value if a.priority.priority else None) == e.gold_priority.value for e, a in pri))
        urgent = [(e, a) for e, a in pri if e.gold_priority.value in ("P1", "P2")]
        metrics["gold_p1_p2_n"] = len(urgent)
        metrics["p1_p2_under_prioritised"] = sum(
            1 for e, a in urgent if not a.priority.priority or _RANK[a.priority.priority.value] > _RANK[e.gold_priority.value])
        notes.append("Gold impact/urgency are the issue family's most likely levels (synthetic labels), so "
                     "priority accuracy measures agreement with that convention.")

    sec = [(e, a) for e, a in rows if e.gold_category == "Security Incident"]
    if sec:
        metrics["security_n"] = len(sec)
        metrics["security_recall"] = _r(statistics.mean(
            a.classification is not None and a.classification.category == "Security Incident" for e, a in sec))

    # accuracy per confidence band
    by_band: dict[str, list[bool]] = {}
    for (e, a), ok in zip(rows, cat_ok):
        band = a.classification_confidence.band.value if a.classification_confidence else "None"
        by_band.setdefault(band, []).append(ok)
    for band, oks in sorted(by_band.items()):
        metrics[f"accuracy_when_{band.lower()}_n{len(oks)}"] = _r(statistics.mean(oks))

    # neighbour vote alone (independent signal)
    voted = [(e, a) for e, a in rows if a.neighbour_vote and a.neighbour_vote.category]
    metrics["neighbour_vote_coverage"] = _r(len(voted) / n) if n else None
    if voted:
        metrics["neighbour_vote_category_accuracy"] = _r(statistics.mean(
            a.neighbour_vote.category == e.gold_category for e, a in voted))
    return [EvaluationSection(name="classification", n_examples=n, metrics=metrics, notes=notes)]

"""MTTR analytics (FR-09). Methodology: SOLUTION_DESIGN.md section 14.

Owner: Venkatesh.

* baseline            = historical_tickets resolved in the period (synthetic, label it)
* assistant_supported = incoming_tickets resolved in the period that have >= 1 analysis
* MTTR = mean(resolved_at - created_at) in hours; also median; by priority and category
* recommendation_latency = analyses.total_latency_ms p50/p95 (system latency, NOT resolution time)
Never invent or extrapolate numbers here; projections belong in the evaluation report.
"""

from __future__ import annotations

import json
import statistics
from datetime import datetime

from resolveiq.core.schemas import LatencyStats, MTTRReport, MTTRStats
from resolveiq.database.database import from_db_timestamp, to_db_timestamp, utc_now
from resolveiq.database.ticket_repository import db_connection

OWNER = "Venkatesh"


def _stats(rows: list[tuple[float, str | None, str | None]]) -> MTTRStats:
    """rows = (hours, priority, category)."""
    if not rows:
        return MTTRStats(ticket_count=0)
    hours = [h for h, _, _ in rows]

    def group(idx: int) -> dict[str, float]:
        buckets: dict[str, list[float]] = {}
        for row in rows:
            if row[idx]:
                buckets.setdefault(row[idx], []).append(row[0])
        return {k: round(statistics.mean(v), 2) for k, v in sorted(buckets.items())}

    return MTTRStats(ticket_count=len(rows), mean_hours=round(statistics.mean(hours), 2),
                     median_hours=round(statistics.median(hours), 2), by_priority=group(1), by_category=group(2))


def _period(column: str, start: datetime | None, end: datetime | None) -> tuple[str, list[str]]:
    sql, params = "", []
    if start is not None:
        sql += f" AND {column} >= ?"
        params.append(to_db_timestamp(start))
    if end is not None:
        sql += f" AND {column} <= ?"
        params.append(to_db_timestamp(end))
    return sql, params


def _percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, int(round(q * (len(ordered) - 1))))], 1)


def calculate_mttr(period_start: datetime | None = None, period_end: datetime | None = None) -> MTTRReport:
    """Period order is validated by the API. Empty groups give count 0 and None values."""
    with db_connection() as conn:
        where, params = _period("resolved_at", period_start, period_end)
        baseline_rows = [
            ((from_db_timestamp(r["resolved_at"]) - from_db_timestamp(r["created_at"])).total_seconds() / 3600,
             r["priority"], r["category"])
            for r in conn.execute("SELECT created_at, resolved_at, priority, category FROM historical_tickets "
                                  f"WHERE resolved_at IS NOT NULL{where}", params)
        ]
        where_i, params_i = _period("i.resolved_at", period_start, period_end)
        assisted_rows = []
        for r in conn.execute(
                "SELECT i.ticket_id, i.created_at, i.resolved_at, "
                "(SELECT result_json FROM analyses a WHERE a.ticket_id = i.ticket_id "
                " ORDER BY a.requested_at DESC, a.rowid DESC LIMIT 1) AS result_json "
                f"FROM incoming_tickets i WHERE i.status = 'Resolved'{where_i} "
                "AND EXISTS (SELECT 1 FROM analyses a WHERE a.ticket_id = i.ticket_id)", params_i):
            result = json.loads(r["result_json"])
            hours = (from_db_timestamp(r["resolved_at"]) - from_db_timestamp(r["created_at"])).total_seconds() / 3600
            assisted_rows.append((hours, (result.get("priority") or {}).get("priority"),
                                  (result.get("classification") or {}).get("category")))
        where_a, params_a = _period("requested_at", period_start, period_end)
        latencies = [r[0] for r in conn.execute(
            f"SELECT total_latency_ms FROM analyses WHERE total_latency_ms IS NOT NULL{where_a}", params_a)]

    notes = [
        "Baseline = synthetic historical tickets; their resolution times were generated from assumed ranges per "
        "priority (datasets/dataset_card.md). It is a simulated manual-workflow baseline, not measured data.",
        "Assistant-supported = tickets submitted through ResolveIQ and confirmed resolved by an analyst "
        f"(n={len(assisted_rows)}). Prototype/demo data; small samples are not evidence of an MTTR improvement.",
        "Recommendation latency is system response time, not resolution time.",
    ]
    if assisted_rows and len(assisted_rows) < 30:
        notes.append("Fewer than 30 assistant-supported tickets: do not compare means with the baseline.")
    return MTTRReport(
        generated_at=utc_now().replace(microsecond=0), period_start=period_start, period_end=period_end,
        baseline=_stats(baseline_rows), assistant_supported=_stats(assisted_rows),
        recommendation_latency=LatencyStats(count=len(latencies), p50_ms=_percentile(latencies, 0.5),
                                            p95_ms=_percentile(latencies, 0.95)),
        baseline_is_synthetic=True, notes=notes,
    )

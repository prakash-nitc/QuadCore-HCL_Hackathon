"""MTTR analytics (FR-09). Methodology: SOLUTION_DESIGN.md section 14.

Owner: Venky.

* baseline            = historical_tickets resolved in the period (synthetic, label it)
* assistant_supported = incoming_tickets resolved in the period that have >= 1 analysis
* MTTR = mean(resolved_at - created_at) in hours; also median; by priority and category
* recommendation_latency = analyses.total_latency_ms p50/p95 (system latency, NOT resolution time)
Never invent or extrapolate numbers here; projections belong in the evaluation report.
"""

from __future__ import annotations

from datetime import datetime

from resolveiq.core.errors import not_implemented
from resolveiq.core.schemas import MTTRReport

OWNER = "Venky"


def calculate_mttr(period_start: datetime | None = None, period_end: datetime | None = None) -> MTTRReport:
    """Period order is validated by the API. Empty groups give count 0 and None values."""
    not_implemented("calculate_mttr", OWNER)

"""Deterministic priority from impact x urgency + business overrides (FR-01).

Owner: Pranay. Configuration: resolveiq/config/priority_matrix.json (via settings).

Rules:
* completeness == Insufficient, or impact/urgency unknown -> priority=None,
  pending_reason set ("Pending triage").
* matrix_priority = matrix[impact][urgency]; then apply every override whose `when`
  conditions all match (category / subcategory / environment) by raising the
  priority to at least minimum_priority. Record override IDs in overrides_applied.
* label = priority_labels[priority].
"""

from __future__ import annotations

from resolveiq.core.errors import not_implemented
from resolveiq.core.schemas import Completeness, Environment, Level, PriorityResult

OWNER = "Pranay"


def calculate_priority(
    impact: Level | None,
    urgency: Level | None,
    *,
    category: str | None,
    subcategory: str | None,
    environment: Environment | None,
    completeness: Completeness,
) -> PriorityResult:
    """Pure function; no LLM involvement. Never raises for valid enum inputs."""
    not_implemented("calculate_priority", OWNER)

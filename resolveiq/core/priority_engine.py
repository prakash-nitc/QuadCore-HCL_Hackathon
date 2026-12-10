"""Deterministic priority from impact x urgency + business overrides (FR-01).

Owner: Pranay. Configuration: resolveiq/config/priority_matrix.json (via settings).

Rules:
* completeness == Insufficient, or impact/urgency unknown -> priority=None,
  pending_reason set ("Pending triage").
* matrix_priority = matrix[impact][urgency]; then apply every override whose `when`
  conditions all match (category / subcategory / environment) by raising the
  priority to at least minimum_priority. Overrides that actually raised the
  priority are recorded in overrides_applied.
* label = priority_labels[priority].
"""

from __future__ import annotations

from resolveiq.core.errors import ConfigError
from resolveiq.core.schemas import Completeness, Environment, Level, Priority, PriorityResult
from resolveiq.core.settings import get_settings

OWNER = "Pranay"

_OVERRIDE_KEYS = frozenset({"category", "subcategory", "environment"})


def _rank(priority: Priority) -> int:
    """P1 -> 1 (most urgent) ... P4 -> 4."""
    return int(priority.value[1:])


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
    config = get_settings().priority_matrix

    if completeness == Completeness.INSUFFICIENT:
        return PriorityResult(
            impact=impact,
            urgency=urgency,
            pending_reason="Pending triage: the ticket does not contain enough information to assess impact and urgency.",
        )
    if impact is None or urgency is None:
        missing = [name for name, value in (("impact", impact), ("urgency", urgency)) if value is None]
        return PriorityResult(
            impact=impact,
            urgency=urgency,
            pending_reason=f"Pending triage: {' and '.join(missing)} could not be determined.",
        )

    matrix_priority = Priority(config.matrix[impact.value][urgency.value])
    final = matrix_priority
    applied: list[str] = []
    context = {
        "category": category,
        "subcategory": subcategory,
        "environment": environment.value if environment else None,
    }
    for override in config.overrides:
        unknown = set(override.when) - _OVERRIDE_KEYS
        if unknown:
            raise ConfigError(f"override {override.id} uses unsupported condition(s) {sorted(unknown)}")
        if all(context[key] == value for key, value in override.when.items()):
            minimum = Priority(override.minimum_priority)
            if _rank(minimum) < _rank(final):
                final = minimum
                applied.append(override.id)

    return PriorityResult(
        priority=final,
        label=config.priority_labels[final.value],
        impact=impact,
        urgency=urgency,
        matrix_priority=matrix_priority,
        overrides_applied=applied,
    )

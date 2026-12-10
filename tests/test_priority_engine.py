"""Priority engine tests (owner: Pranay). Expected values come from the shared config, not a copy."""

from __future__ import annotations

import pytest

from resolveiq.core.priority_engine import calculate_priority
from resolveiq.core.schemas import Completeness, Environment, Level, Priority
from resolveiq.core.settings import get_settings

LEVELS = list(Level)


@pytest.mark.parametrize("impact", LEVELS)
@pytest.mark.parametrize("urgency", LEVELS)
def test_every_matrix_combination(impact: Level, urgency: Level) -> None:
    cfg = get_settings().priority_matrix
    result = calculate_priority(
        impact, urgency, category="Hardware & Devices", subcategory="Printer/Scanner",
        environment=Environment.END_USER_DEVICE, completeness=Completeness.COMPLETE,
    )
    expected = Priority(cfg.matrix[impact.value][urgency.value])
    assert result.priority == result.matrix_priority == expected
    assert result.label == cfg.priority_labels[expected.value]
    assert result.overrides_applied == [] and result.pending_reason is None


def test_known_matrix_anchor_values() -> None:
    """Spot-check the documented matrix (SOLUTION_DESIGN 9.4)."""
    p = lambda i, u: calculate_priority(i, u, category=None, subcategory=None, environment=None,  # noqa: E731
                                        completeness=Completeness.COMPLETE).priority
    assert p(Level.HIGH, Level.HIGH) == Priority.P1
    assert p(Level.LOW, Level.HIGH) == Priority.P3
    assert p(Level.LOW, Level.LOW) == Priority.P4


def test_security_override_raises_to_p2() -> None:
    r = calculate_priority(Level.LOW, Level.LOW, category="Security Incident", subcategory="Phishing",
                           environment=Environment.END_USER_DEVICE, completeness=Completeness.COMPLETE)
    assert r.matrix_priority == Priority.P4 and r.priority == Priority.P2
    assert r.overrides_applied == ["SECURITY_MIN_P2"]


def test_override_never_lowers_priority() -> None:
    r = calculate_priority(Level.HIGH, Level.HIGH, category="Security Incident", subcategory="Malware Alert",
                           environment=Environment.PRODUCTION, completeness=Completeness.COMPLETE)
    assert r.priority == Priority.P1 and r.overrides_applied == []


def test_production_server_down_override_requires_all_conditions() -> None:
    kwargs = dict(category="Database & Infrastructure", subcategory="Server/VM Down", completeness=Completeness.COMPLETE)
    prod = calculate_priority(Level.LOW, Level.MEDIUM, environment=Environment.PRODUCTION, **kwargs)
    uat = calculate_priority(Level.LOW, Level.MEDIUM, environment=Environment.UAT, **kwargs)
    assert prod.priority == Priority.P2 and prod.overrides_applied == ["PROD_SERVER_DOWN_MIN_P2"]
    assert uat.priority == Priority.P4 and uat.overrides_applied == []


@pytest.mark.parametrize(("impact", "urgency"), [(None, Level.HIGH), (Level.HIGH, None), (None, None)])
def test_unknown_impact_or_urgency_is_pending(impact, urgency) -> None:
    r = calculate_priority(impact, urgency, category=None, subcategory=None, environment=None,
                           completeness=Completeness.COMPLETE)
    assert r.priority is None and r.label is None and "Pending triage" in r.pending_reason


def test_insufficient_input_is_pending_even_with_levels() -> None:
    r = calculate_priority(Level.HIGH, Level.HIGH, category=None, subcategory=None, environment=None,
                           completeness=Completeness.INSUFFICIENT)
    assert r.priority is None and "not contain enough information" in r.pending_reason


def test_partial_input_still_gets_priority() -> None:
    r = calculate_priority(Level.MEDIUM, Level.MEDIUM, category=None, subcategory=None, environment=None,
                           completeness=Completeness.PARTIAL)
    assert r.priority == Priority.P3

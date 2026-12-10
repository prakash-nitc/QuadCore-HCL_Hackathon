"""Append-only audit records (FR-08).

Owner: Suryashis. Tables: analyses (insert only), ticket_events (analysis events).
"""

from __future__ import annotations

from datetime import datetime

from resolveiq.core.errors import not_implemented
from resolveiq.core.schemas import AccessContext, AnalysisResult, AuditRecord

OWNER = "Suryashis"


def save_analysis(analysis: AnalysisResult) -> None:
    """Insert one analyses row (result_json = analysis.model_dump_json()) plus
    'analysis_requested' and 'recommendation_returned' ticket_events. Never updates rows."""
    not_implemented("save_analysis", OWNER)


def get_audit_record(analysis_id: str, access: AccessContext) -> AuditRecord:
    """Analysis + its feedback + resolution time. Restricted evidence is removed/redacted
    for callers who may not view it. Raises AnalysisNotFound."""
    not_implemented("get_audit_record", OWNER)


def export_audit_records(
    access: AccessContext, since: datetime | None = None, until: datetime | None = None
) -> list[AuditRecord]:
    """Export for evaluation/worked examples, with the same redaction rules as get_audit_record."""
    not_implemented("export_audit_records", OWNER)

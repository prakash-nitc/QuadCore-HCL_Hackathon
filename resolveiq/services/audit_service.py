"""Append-only audit records (FR-08).

Owner: Suryashis. Tables: analyses (insert only), ticket_events (analysis events).

Redaction: an audit record may reference Restricted tickets (if the analysis was run by a
security analyst). For callers who may not view them, every reference is removed before the
record is returned, so restricted evidence never leaks through the audit API or exports.
"""

from __future__ import annotations

import json
from datetime import datetime

from resolveiq.core.errors import AnalysisNotFound
from resolveiq.core.schemas import (
    AccessContext,
    AnalysisResult,
    AuditRecord,
    EvidenceAgreement,
    EvidenceStrength,
    FeedbackRecord,
    TicketEventType,
)
from resolveiq.database.database import from_db_timestamp, to_db_timestamp
from resolveiq.database.ticket_repository import db_connection, get_tickets_by_ids

OWNER = "Suryashis"


def save_analysis(analysis: AnalysisResult) -> None:
    """Insert one analyses row (result_json = analysis.model_dump_json()) plus
    'analysis_requested' and 'recommendation_returned' ticket_events. Never updates rows."""
    v = analysis.versions
    with db_connection() as conn:
        conn.execute(
            "INSERT INTO analyses (analysis_id, ticket_id, requested_at, recommendation_at, decision, degraded_mode, "
            "total_latency_ms, llm_model, embedding_model, thresholds_version, index_version, result_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (analysis.analysis_id, analysis.ticket_id, to_db_timestamp(analysis.requested_at),
             to_db_timestamp(analysis.recommendation_at) if analysis.recommendation_at else None,
             analysis.decision.action.value, int(analysis.decision.degraded_mode),
             analysis.latency_ms.get("total_ms"), v.llm_model, v.embedding_model, v.thresholds_version,
             v.index_version, analysis.model_dump_json()),
        )
        events = [(TicketEventType.ANALYSIS_REQUESTED, analysis.requested_at)]
        if analysis.recommendation_at:
            events.append((TicketEventType.RECOMMENDATION_RETURNED, analysis.recommendation_at))
        for event_type, at in events:
            conn.execute(
                "INSERT INTO ticket_events (ticket_id, analysis_id, event_type, occurred_at, details_json) "
                "VALUES (?, ?, ?, ?, ?)",
                (analysis.ticket_id, analysis.analysis_id, event_type.value, to_db_timestamp(at),
                 json.dumps({"decision": analysis.decision.action.value})),
            )


def _referenced_ids(a: AnalysisResult) -> set[str]:
    ids = {d.ticket_id for d in a.duplicates}
    if a.retrieval:
        ids |= {m.ticket.ticket_id for m in a.retrieval.matches}
    if a.evidence:
        ids |= {m.ticket.ticket_id for m in a.evidence.evidence + a.evidence.below_floor}
    if a.recommendation:
        for p in a.recommendation.resolution_paths:
            ids |= set(p.supporting_ticket_ids)
    return ids


def redact(analysis: AnalysisResult, access: AccessContext) -> AnalysisResult:
    """Remove every reference to tickets the caller may not view (Restricted)."""
    ids = _referenced_ids(analysis)
    if not ids:
        return analysis
    hidden = ids - set(get_tickets_by_ids(sorted(ids), access))
    if not hidden:
        return analysis
    data = json.loads(analysis.model_dump_json())

    def keep(m):
        return m["ticket"]["ticket_id"] not in hidden

    if data.get("retrieval"):
        matches = [m for m in data["retrieval"]["matches"] if keep(m)]
        for i, m in enumerate(matches, 1):
            m["rank"] = i
        data["retrieval"]["matches"] = matches
    ev = data.get("evidence")
    if ev:
        ev["evidence"] = [m for m in ev["evidence"] if keep(m)]
        ev["below_floor"] = [m for m in ev["below_floor"] if keep(m)]
        groups = []
        for g in ev["groups"]:
            g["ticket_ids"] = [t for t in g["ticket_ids"] if t not in hidden]
            if g["ticket_ids"]:
                groups.append(g)
        ev["groups"] = groups
        if not ev["evidence"]:
            ev.update(sufficient=False, strength=EvidenceStrength.NONE.value,
                      agreement=EvidenceAgreement.NOT_APPLICABLE.value, dominant_root_cause_code=None,
                      agreement_ratio=None, recurrence_count=0, groups=[])
    rec = data.get("recommendation")
    if rec:
        paths = []
        for p in rec["resolution_paths"]:
            p["supporting_ticket_ids"] = [t for t in p["supporting_ticket_ids"] if t not in hidden]
            p["citations"] = [c for c in p["citations"] if c["ticket_id"] not in hidden]
            if p["supporting_ticket_ids"]:
                paths.append(p)
        rec["resolution_paths"] = paths
    data["duplicates"] = [d for d in data["duplicates"] if d["ticket_id"] not in hidden]
    data["decision"]["duplicate_of_open"] = [t for t in data["decision"]["duplicate_of_open"] if t not in hidden]
    data["warnings"] = [*data["warnings"],
                        f"{len(hidden)} restricted ticket reference(s) redacted for your role."]
    return AnalysisResult.model_validate(data)


def _feedback(conn, analysis_id: str) -> list[FeedbackRecord]:
    rows = conn.execute(
        "SELECT feedback_id, analysis_id, ticket_id, target_type, target_ref, verdict, override_value, comment, "
        "reviewer_role, created_at FROM feedback WHERE analysis_id = ? ORDER BY feedback_id", (analysis_id,)).fetchall()
    return [FeedbackRecord(feedback_id=r["feedback_id"], analysis_id=r["analysis_id"], ticket_id=r["ticket_id"],
                           target_type=r["target_type"], target_ref=r["target_ref"], verdict=r["verdict"],
                           override_value=r["override_value"], comment=r["comment"],
                           reviewer_role=r["reviewer_role"], created_at=from_db_timestamp(r["created_at"]))
            for r in rows]


def _record(conn, row, access: AccessContext) -> AuditRecord:
    analysis = redact(AnalysisResult.model_validate_json(row["result_json"]), access)
    resolved = conn.execute("SELECT resolved_at FROM incoming_tickets WHERE ticket_id = ?",
                            (row["ticket_id"],)).fetchone()
    return AuditRecord(analysis=analysis, feedback=_feedback(conn, row["analysis_id"]),
                       resolved_at=from_db_timestamp(resolved["resolved_at"]) if resolved else None)


def get_audit_record(analysis_id: str, access: AccessContext) -> AuditRecord:
    """Analysis + its feedback + resolution time. Restricted evidence is removed/redacted
    for callers who may not view it. Raises AnalysisNotFound."""
    with db_connection() as conn:
        row = conn.execute("SELECT analysis_id, ticket_id, result_json FROM analyses WHERE analysis_id = ?",
                           (analysis_id,)).fetchone()
        if row is None:
            raise AnalysisNotFound(f"analysis {analysis_id} not found")
        return _record(conn, row, access)


def latest_analysis_id(ticket_id: str) -> str | None:
    with db_connection() as conn:
        row = conn.execute("SELECT analysis_id FROM analyses WHERE ticket_id = ? ORDER BY requested_at DESC, rowid DESC "
                           "LIMIT 1", (ticket_id,)).fetchone()
    return row[0] if row else None


def export_audit_records(
    access: AccessContext, since: datetime | None = None, until: datetime | None = None
) -> list[AuditRecord]:
    """Export for evaluation/worked examples, with the same redaction rules as get_audit_record."""
    sql, params = "SELECT analysis_id, ticket_id, result_json FROM analyses WHERE 1=1", []
    if since is not None:
        sql += " AND requested_at >= ?"
        params.append(to_db_timestamp(since))
    if until is not None:
        sql += " AND requested_at <= ?"
        params.append(to_db_timestamp(until))
    with db_connection() as conn:
        rows = conn.execute(sql + " ORDER BY requested_at, rowid", params).fetchall()
        return [_record(conn, r, access) for r in rows]

-- ResolveIQ shared SQLite schema (contracts-v1)
-- Owner: Prakash. Other modules must not create their own tables; request changes via PR.
--
-- Conventions
--   * All timestamps are ISO-8601 UTC text, written by database.to_db_timestamp(),
--     e.g. '2026-12-10T09:30:00+00:00'. Same format everywhere => text order = time order.
--   * Lists/objects are stored as JSON text in *_json columns.
--   * All SQL in the codebase must be parameterised (? placeholders). No string formatting.
--
-- Table               | Written by                                   | Read by
-- --------------------|----------------------------------------------|------------------------------------------
-- historical_tickets  | ticket_repository.insert_historical_tickets  | repository, search, retrieval, indexer, mttr
-- ticket_eval_labels  | ticket_repository.insert_historical_tickets  | eval/* ONLY (never the runtime pipeline)
-- incoming_tickets    | ticket_repository.insert_incoming_ticket,    | orchestrator, feedback, mttr
--                     | feedback_service.resolve_ticket (resolution) |
-- analyses            | audit_service.save_analysis (append-only)    | audit, feedback, mttr, eval
-- feedback            | feedback_service.save_feedback               | audit, eval, ui (via API)
-- ticket_events       | orchestrator (via audit_service), feedback   | mttr
-- schema_meta         | database.init_db, index_builder              | health, audit

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS historical_tickets (
    ticket_id             TEXT PRIMARY KEY,
    title                 TEXT NOT NULL,
    description           TEXT NOT NULL,
    symptoms_json         TEXT NOT NULL DEFAULT '[]',
    affected_service      TEXT NOT NULL,
    environment           TEXT NOT NULL CHECK (environment IN ('Production','UAT','Development','End-user device')),
    category              TEXT NOT NULL,
    subcategory           TEXT NOT NULL,
    impact                TEXT NOT NULL CHECK (impact  IN ('High','Medium','Low')),
    urgency               TEXT NOT NULL CHECK (urgency IN ('High','Medium','Low')),
    priority              TEXT NOT NULL CHECK (priority IN ('P1','P2','P3','P4')),
    assignment_group      TEXT NOT NULL,
    status                TEXT NOT NULL CHECK (status IN ('Open','In Progress','Resolved','Closed')),
    root_cause            TEXT,
    root_cause_code       TEXT,
    resolution_steps_json TEXT NOT NULL DEFAULT '[]',
    created_at            TEXT NOT NULL,
    resolved_at           TEXT,
    sensitivity           TEXT NOT NULL DEFAULT 'Normal' CHECK (sensitivity IN ('Normal','Restricted')),
    data_source           TEXT NOT NULL DEFAULT 'synthetic-v1',
    CHECK (
        (status IN ('Resolved','Closed') AND resolved_at IS NOT NULL AND resolved_at > created_at
             AND root_cause_code IS NOT NULL)
        OR (status IN ('Open','In Progress') AND resolved_at IS NULL)
    )
);
CREATE INDEX IF NOT EXISTS ix_hist_status    ON historical_tickets(status);
CREATE INDEX IF NOT EXISTS ix_hist_service   ON historical_tickets(affected_service);
CREATE INDEX IF NOT EXISTS ix_hist_category  ON historical_tickets(category, subcategory);
CREATE INDEX IF NOT EXISTS ix_hist_created   ON historical_tickets(created_at);

-- Evaluation ground truth. Kept in its own table so runtime queries never see it.
CREATE TABLE IF NOT EXISTS ticket_eval_labels (
    ticket_id        TEXT PRIMARY KEY REFERENCES historical_tickets(ticket_id) ON DELETE CASCADE,
    issue_family_id  TEXT NOT NULL,
    duplicate_of     TEXT REFERENCES historical_tickets(ticket_id)
);

-- Tickets submitted for analysis through the app (demo / experiment).
CREATE TABLE IF NOT EXISTS incoming_tickets (
    ticket_id                TEXT PRIMARY KEY,
    title                    TEXT NOT NULL,
    description              TEXT NOT NULL,
    symptoms_json            TEXT NOT NULL DEFAULT '[]',
    affected_service         TEXT,
    environment              TEXT CHECK (environment IS NULL OR environment IN ('Production','UAT','Development','End-user device')),
    created_at               TEXT NOT NULL,
    status                   TEXT NOT NULL DEFAULT 'Open' CHECK (status IN ('Open','Resolved')),
    resolved_at              TEXT,
    resolved_root_cause_code TEXT,
    resolution_notes         TEXT,
    recommendation_accepted  INTEGER CHECK (recommendation_accepted IS NULL OR recommendation_accepted IN (0,1)),
    CHECK ((status = 'Resolved') = (resolved_at IS NOT NULL)),
    CHECK (resolved_at IS NULL OR resolved_at >= created_at)
);

-- One row per analysis. Append-only (enforced by triggers below).
CREATE TABLE IF NOT EXISTS analyses (
    analysis_id         TEXT PRIMARY KEY,
    ticket_id           TEXT NOT NULL REFERENCES incoming_tickets(ticket_id),
    requested_at        TEXT NOT NULL,
    recommendation_at   TEXT,
    decision            TEXT NOT NULL CHECK (decision IN
                          ('RECOMMEND','RECOMMEND_WITH_CAUTION','REVIEW_ALTERNATIVES','REQUEST_INFO','ESCALATE')),
    degraded_mode       INTEGER NOT NULL DEFAULT 0 CHECK (degraded_mode IN (0,1)),
    total_latency_ms    REAL,
    llm_model           TEXT,
    embedding_model     TEXT,
    thresholds_version  TEXT,
    index_version       TEXT,
    result_json         TEXT NOT NULL      -- full AnalysisResult (input stored PII-masked)
);
CREATE INDEX IF NOT EXISTS ix_analyses_ticket ON analyses(ticket_id);

CREATE TRIGGER IF NOT EXISTS analyses_no_update BEFORE UPDATE ON analyses
BEGIN SELECT RAISE(ABORT, 'analyses is append-only'); END;
CREATE TRIGGER IF NOT EXISTS analyses_no_delete BEFORE DELETE ON analyses
BEGIN SELECT RAISE(ABORT, 'analyses is append-only'); END;

CREATE TABLE IF NOT EXISTS feedback (
    feedback_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_id     TEXT NOT NULL REFERENCES analyses(analysis_id),
    ticket_id       TEXT NOT NULL REFERENCES incoming_tickets(ticket_id),
    target_type     TEXT NOT NULL CHECK (target_type IN ('match','path','recommendation','classification')),
    target_ref      TEXT,
    verdict         TEXT NOT NULL CHECK (verdict IN ('useful','incorrect','unresolved','override')),
    override_value  TEXT,
    comment         TEXT,
    reviewer_role   TEXT NOT NULL CHECK (reviewer_role IN ('analyst','security_analyst')),
    created_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_feedback_analysis ON feedback(analysis_id);

-- Timestamped lifecycle events for MTTR (FR-09).
CREATE TABLE IF NOT EXISTS ticket_events (
    event_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id     TEXT NOT NULL REFERENCES incoming_tickets(ticket_id),
    analysis_id   TEXT REFERENCES analyses(analysis_id),
    event_type    TEXT NOT NULL CHECK (event_type IN
                    ('created','analysis_requested','recommendation_returned','reviewed','resolved')),
    occurred_at   TEXT NOT NULL,
    details_json  TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS ix_events_ticket ON ticket_events(ticket_id, event_type);

INSERT OR IGNORE INTO schema_meta(key, value) VALUES ('schema_version', 'contracts-v1');

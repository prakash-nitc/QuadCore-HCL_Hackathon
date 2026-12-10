# Module Contracts

The shared interfaces every member codes against. Signatures here are copied from the code. If you need to change one, follow [§7](#7-changing-a-contract).

- **Data models:** [`resolveiq/core/schemas.py`](../resolveiq/core/schemas.py) (Pydantic v2, `contracts-v1`)
- **Configuration:** [`resolveiq/config/`](../resolveiq/config/) via [`resolveiq/core/settings.py`](../resolveiq/core/settings.py)
- **Errors:** [`resolveiq/core/errors.py`](../resolveiq/core/errors.py)
- **Mock data:** [`tests/fixtures/`](../tests/fixtures/) (`load_sample_data()`, `build_sample_analysis()`)

---

## 1. Ground rules (apply to every module)

| Rule | What it means in code |
|---|---|
| **Fail explicitly** | Unimplemented code calls `not_implemented(function, owner)`, which raises `NotImplementedYet`. Never return placeholder "success" values. |
| **Shared errors only** | Raise the types in `core/errors.py`. The API maps them to HTTP codes in one place (§5.2). |
| **UTC everywhere** | Datetimes are timezone-aware and normalised to UTC (`UTCDatetime`). Naive datetimes are rejected. SQLite stores `database.to_db_timestamp(dt)` text. |
| **Parameterised SQL** | `?` placeholders only. Use `database.connect()`; never format values into SQL strings. |
| **Access is server-side** | Every user-facing read takes an `AccessContext`, built only by `core.access.resolve_access`. Restricted tickets are filtered **inside** the query (Chroma `where` / SQL `WHERE`), not after it. |
| **Evaluation labels are isolated** | `issue_family_id` and `duplicate_of` exist only in `EvaluationLabels` and the `ticket_eval_labels` table. Runtime code never reads them; only `eval/*` may call `get_eval_labels()`. A test enforces that no runtime model contains these fields. |
| **Ticket text is untrusted** | Put it in delimited data blocks in prompts and tell the model to ignore instructions inside it. Render it as plain text in the UI. |
| **No secrets in code** | Keys come only from environment variables or `.env` (git-ignored). Never log keys or unmasked ticket text. |
| **Config is the single source of truth** | Taxonomy, priority matrix, thresholds, model IDs and paths come from `get_settings()`. Do not copy values into code or prompts. |

---

## 2. Shared configuration (`get_settings()`)

| Setting | Source | Default |
|---|---|---|
| `taxonomy` (8 categories, 36 subcategories, services, assignment groups) | `config/taxonomy.json` | `taxonomy-v1` |
| `priority_matrix` (impact/urgency definitions, matrix, overrides, rules) | `config/priority_matrix.json` | `priority-v1` |
| `thresholds` (retrieval, evidence, classification, input) | `config/thresholds.json` | `provisional-0`, **`calibrated: false`** |
| `groq_api_key` | env `GROQ_API_KEY` | none |
| `groq_model` | env `GROQ_MODEL` | `openai/gpt-oss-120b` (verified 2026-12-10) |
| `embedding_model` / `embedding_dimension` | env `RESOLVEIQ_EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` / 384 |
| `chroma_collection` | env `RESOLVEIQ_CHROMA_COLLECTION` | `resolveiq_tickets` |
| `db_path` | env `RESOLVEIQ_DB_PATH` | `storage/resolveiq.db` |
| `vector_index_path` | env `RESOLVEIQ_VECTOR_INDEX_PATH` | `storage/chroma` |
| `dataset_dir` | env `RESOLVEIQ_DATASET_DIR` | `datasets` |
| `analyst_api_key`, `security_analyst_api_key` | env `RESOLVEIQ_ANALYST_KEY`, `RESOLVEIQ_SECURITY_ANALYST_KEY` | none |

**Provisional thresholds.** Every value in `thresholds.json` is a starting point and is **uncalibrated**. Calibrate on the dev set (SOLUTION_DESIGN §12.4), then bump `version` and set `calibrated: true`. `/health` and every `VersionInfo` report the version, so results are always traceable.

---

## 3. Data models (summary)

| Model | Purpose | Produced by → consumed by |
|---|---|---|
| `TicketText` | Problem fields shared by incoming and historical tickets; the only input to `build_embedding_text` | – |
| `TicketInput` | Incoming ticket: **no labels, root cause or resolution** | API → orchestrator |
| `HistoricalTicket` | Runtime view of a dataset ticket: labels, status, root cause + code, resolution, timestamps, sensitivity. **No evaluation labels.** | repository → retrieval, UI |
| `EvaluationLabels` | `issue_family_id`, `duplicate_of` (**evaluation only**) | dataset → eval |
| `LabelledHistoricalTicket` | `{ticket, labels}`; `from_flat()` / `to_flat()` for JSONL rows | generator → repository/eval |
| `EvaluationExample` | Dev/test/special ticket + gold labels + expected action | generator → eval |
| `PreprocessedTicket` | Masked ticket + `embedding_text` + completeness | preprocessor → classifier, retrieval |
| `AccessContext` | Role + authenticated flag (server-built) | API → everything user-facing |
| `SearchFilters` | Analyst filters (FR-07); taxonomy-validated, date range checked | API → search, retrieval |
| `SearchHit` / `SearchResponse` | Search output (similarity is `None` when browsing) | search → API |
| `ClassificationResult` | Category, subcategory, impact, urgency, rationales, ambiguity, `source` | classifier → priority, policy |
| `NeighbourVote` | Similarity-weighted vote over resolved neighbours | neighbour_vote → confidence |
| `ClassificationConfidence` | Band + agreement flags + vote share + reasons | confidence → policy |
| `PriorityResult` | Priority **or** pending reason, matrix result, overrides applied | priority engine → policy |
| `RetrievedTicket` / `RetrievalResult` | Ranked matches (all statuses); validator enforces sorted order and ranks 1..n | retrieval → vote, duplicates, evidence |
| `DuplicateCandidate` | Open/In Progress ticket matching the duplicate rule, with reasons | duplicate detector → policy, UI |
| `EvidenceGroup` / `EvidenceAssessment` | Evidence ≥ floor, below-floor list, root-cause groups, agreement, strength, `sufficient` | evidence assessor → generator, policy |
| `ResolutionPath` / `Citation` / `RecommendationResult` | Paths with cited IDs. After validation, `citations_validated=True` and verbatim citations. | generator → validator → policy, UI |
| `DecisionResult` | Action (5 outcomes), reasons, mandatory escalation, duplicates, degraded mode | policy → UI, audit |
| `VersionInfo` | Model, prompt, config and index versions | orchestrator → audit |
| `AnalysisRequest` / `AnalysisResult` | API request / full pipeline output | orchestrator → API, audit |
| `FeedbackRequest` / `FeedbackRecord` | Analyst verdicts (FR-06) | API → feedback service |
| `ResolveRequest` / `ResolveResponse` | Analyst-confirmed resolution timestamp (FR-09) | API → feedback service |
| `MTTRStats` / `LatencyStats` / `MTTRReport` | MTTR baseline vs assistant-supported, plus latency | mttr service → API |
| `AuditRecord` | Analysis + feedback + resolution time | audit service → API |
| `IndexBuildReport` / `EvaluationSection` / `HealthResponse` | Indexing, evaluation and health outputs | – |

**Ticket IDs:** historical `INC-000001`; incoming `NEW-000001` (pattern `^[A-Z]{2,5}-\d{4,8}$`). **Analysis IDs:** `AN-<12–32 hex>`. **Root-cause codes:** `UPPER_SNAKE` (e.g. `PWD_CACHED_DEVICE`). **Issue families:** `FAM-017`.

---

## 4. Function contracts

Implemented in the foundation: ✅. Stub: ⏳ (raises `NotImplementedYet` until its owner implements it).

### 4.1 Data and preprocessing (Venky)

| | Signature | Behaviour / errors |
|---|---|---|
| ✅ | `preprocess_ticket(ticket: TicketInput) -> PreprocessedTicket` | Deterministic; normalise whitespace, mask emails/phones/IPs, set completeness (`thresholds.input`), build embedding text. Thin input → `Insufficient` + reasons (no exception). |
| ✅ | `build_embedding_text(ticket: TicketText) -> str` | `"{title}. {description} Symptoms: a; b. Service: X."` Problem fields only. **Index and query must both use this.** |
| ✅ | `generate_dataset(seed: int = 42, n_history: int = 1800, output_dir: Path \| None = None) -> Path` | Same seed → identical files: `history.jsonl`, `dev/test/special.jsonl`, `dataset_card.md`. |
| ✅ | `load_history(path: Path) -> list[LabelledHistoricalTicket]`, `load_examples(path: Path) -> list[EvaluationExample]` | `DataValidationError` naming the bad line. |
| ✅ | `validate_dataset(history, examples) -> list[str]` | Problems as text; empty list = valid. |
| ✅ | `get_issue_families() -> list[dict]` | Catalogue structure owned by Venky. |

### 4.2 Embeddings, index, classification, priority (Pranay)

| | Signature | Behaviour / errors |
|---|---|---|
| ✅ | `embed_text(text: str) -> list[float]` | Normalised, length 384. `ValueError` on empty text, `EmbeddingError` on model failure. |
| ✅ | `embed_texts(texts: list[str], batch_size: int = 64) -> list[list[float]]` | Order preserved; `[]` → `[]`. |
| ✅ | `get_collection(create: bool = False) -> Any` | Chroma collection in **cosine** space. `IndexNotBuilt` if missing and `create=False`. |
| ✅ | `ticket_to_metadata(ticket: HistoricalTicket) -> dict[str, Any]` | Keys/types = `METADATA_FIELDS`; `created_ts` = epoch seconds; never includes evaluation labels. |
| ✅ | `build_vector_index(tickets: Iterable[HistoricalTicket], *, rebuild: bool = False) -> IndexBuildReport` | History split only. `id = ticket_id`, document = `build_embedding_text`. Stores `index_version`. |
| ⏳ | `classify_ticket(ticket: PreprocessedTicket) -> ClassificationResult` | LLM, temperature 0, taxonomy-constrained JSON, one retry on invalid output. No retrieved examples, no confidence number, no priority. Raises `LLMUnavailable` / `LLMOutputInvalid`. |
| ⏳ | `calculate_neighbour_vote(retrieval: RetrievalResult) -> NeighbourVote` | Similarity-weighted over **resolved** matches ≥ floor. No neighbours → empty vote. |
| ⏳ | `vote_to_classification(vote: NeighbourVote) -> ClassificationResult \| None` | Fallback when the LLM fails; impact/urgency `None`; `source="neighbour_vote"`. |
| ⏳ | `calculate_classification_confidence(classification: ClassificationResult \| None, vote: NeighbourVote) -> ClassificationConfidence` | High / Medium / Low per SOLUTION_DESIGN §9.6, always with reasons. |
| ✅ | `calculate_priority(impact: Level \| None, urgency: Level \| None, *, category: str \| None, subcategory: str \| None, environment: Environment \| None, completeness: Completeness) -> PriorityResult` | Matrix + overrides from config. Insufficient input or unknown impact/urgency → `priority=None` + `pending_reason`. |

### 4.3 Retrieval, duplicates, evidence, persistence, search (Prakash)

| | Signature | Behaviour / errors |
|---|---|---|
| ✅ | `get_connection(db_path=None) -> sqlite3.Connection`, `connect(db_path=None)` (context manager), `init_db(db_path=None)` | Row factory, foreign keys on; `connect` commits or rolls back. |
| ✅ | `utc_now()`, `to_db_timestamp(dt) -> str`, `from_db_timestamp(s) -> datetime \| None` | Naive datetimes → `ValueError`. |
| ✅ | `resolve_access(api_key: str \| None, settings: Settings \| None = None) -> AccessContext`, `allowed_sensitivities(access: AccessContext) -> list[Sensitivity]` | See §6. |
| ✅ | `insert_historical_tickets(records: Iterable[LabelledHistoricalTicket]) -> int` | One transaction into `historical_tickets` + `ticket_eval_labels`; `DataValidationError` → nothing inserted. |
| ✅ | `list_history_tickets() -> list[HistoricalTicket]` | **Indexer only** (all sensitivities; not exposed through the API). |
| ✅ | `get_ticket_by_id(ticket_id: str, access: AccessContext) -> HistoricalTicket` | `TicketNotFound` if missing **or hidden** (same error, so restricted IDs can't be probed). |
| ✅ | `get_tickets_by_ids(ticket_ids: list[str], access: AccessContext) -> dict[str, HistoricalTicket]` | Missing or hidden IDs are absent; no error. |
| ✅ | `filter_tickets(filters: SearchFilters, access: AccessContext, limit: int = 50, offset: int = 0) -> tuple[list[HistoricalTicket], int]` | SQL browse, newest first; returns (page, total). |
| ✅ | `insert_incoming_ticket(ticket: TicketInput) -> TicketInput` | Assigns `NEW-xxxxxx` and `created_at` if missing; writes a `created` event. |
| ✅ | `get_incoming_ticket(ticket_id: str) -> TicketInput` | `TicketNotFound`. |
| ✅ | `get_eval_labels(ticket_ids: list[str] \| None = None) -> dict[str, EvaluationLabels]` | **Evaluation only.** |
| ✅ | `retrieve_similar_tickets(ticket: PreprocessedTicket, access: AccessContext, filters: SearchFilters \| None = None, top_k: int \| None = None) -> RetrievalResult` | Cosine top-k; access filter in Chroma `where`; analyst filters optional; **never filters by predicted category**; full records reloaded via `get_tickets_by_ids`. `IndexNotBuilt`, `EmbeddingError`. |
| ✅ | `detect_duplicates(ticket: PreprocessedTicket, retrieval: RetrievalResult, now: datetime \| None = None) -> list[DuplicateCandidate]` | Open/In Progress + same service + within window + ≥ duplicate threshold. Pure function. |
| ✅ | `assess_evidence(retrieval: RetrievalResult) -> EvidenceAssessment` | Floor, grouping by `root_cause_code`, agreement, strength, recurrence. Pure; never raises on empty input. |
| ✅ | `search_tickets(query: str \| None, filters: SearchFilters, access: AccessContext, limit: int = 50) -> SearchResponse` | Query → semantic; no query → SQL browse. |
| ✅ | `retrieve_resolved_tickets(ticket, access, filters=None, top_k=None) -> RetrievalResult`, `retrieve_open_tickets(...)` | Phase 2 helpers in `similarity_search`: the same search restricted to Resolved/Closed (evidence pool → `assess_evidence`) or Open/In Progress (candidate pool → `detect_duplicates`). The orchestrator should call **both**, so resolved history cannot crowd open duplicates out of one top-k. |
| ✅ | `build_chroma_where(filters, access) -> dict`, `search_by_text(text, access, filters=None, top_k=None) -> RetrievalResult` | Access condition is always the first `where` clause; `search_by_text` is shared by retrieval and free-text search. |
| ✅ | `find_duplicate_candidates(ticket, retrieval, now=None, *, threshold) -> list[DuplicateCandidate]` | `detect_duplicates` with an explicit threshold (used for dev calibration only). |
| ✅ | `count_history_tickets()`, `delete_history_tickets()`, `get_meta(key)`, `set_meta(key, value)` | Repository helpers for seeding/health; not exposed through the API. |
| ✅ | `seed_database(dataset_dir=None, reset=False) -> dict` (`python -m resolveiq.database.seed [--reset]`) | Validates the dataset, inserts history + labels, stores the sha256 in `schema_meta`. Re-run with the same file = no-op; a different file needs `--reset`. |
| ✅ | `clean_ticket_text(ticket) -> (ticket, pii_masked)`, `index_text(ticket) -> str` | Preprocessor helpers. `index_text` = clean + `build_embedding_text`; the index builder uses it so index and query text are produced identically. |

### 4.4 LLM, RAG, policy, orchestration, audit (Suryashis)

| | Signature | Behaviour / errors |
|---|---|---|
| ⏳ | `chat_json(system_prompt: str, user_prompt: str, *, temperature: float = 0.0, max_tokens: int = 1024, model: str \| None = None) -> dict[str, Any]` | The only Groq caller. JSON mode, timeout, bounded retries, optional cache. `LLMUnavailable`, `LLMOutputInvalid`. |
| ⏳ | `get_model_id() -> str` | For `VersionInfo`. |
| ⏳ | `build_evidence_context(ticket: PreprocessedTicket, evidence: EvidenceAssessment) -> str` | Delimited evidence blocks (ID, similarity, date, code). `InsufficientEvidence` if empty. |
| ⏳ | `generate_recommendation(ticket: PreprocessedTicket, evidence: EvidenceAssessment, classification: ClassificationResult \| None) -> RecommendationResult` | Unvalidated output (`citations_validated=False`). `InsufficientEvidence` if the gate was skipped; `LLMUnavailable` / `LLMOutputInvalid`. |
| ⏳ | `build_extractive_fallback(evidence: EvidenceAssessment) -> RecommendationResult` | Verbatim top resolutions, `fallback="extractive"`. |
| ⏳ | `validate_citations(recommendation: RecommendationResult, evidence: EvidenceAssessment) -> RecommendationResult` | Drops unknown IDs (`citation_violations`) and uncited paths (`dropped_paths`); copies excerpts verbatim; adds `risk_flags`. Pure; never raises for bad citations. |
| ⏳ | `decide_action(*, completeness: Completeness, classification: ClassificationResult \| None, confidence: ClassificationConfidence \| None, priority: PriorityResult, evidence: EvidenceAssessment \| None, recommendation: RecommendationResult \| None, duplicates: list[DuplicateCandidate], degraded_mode: bool = False) -> DecisionResult` | Rule order in SOLUTION_DESIGN §12.3; P1/Security → `mandatory_escalation`. Pure. |
| ⏳ | `analyze_ticket(ticket: TicketInput, access: AccessContext, filters: SearchFilters \| None = None) -> AnalysisResult` | Full pipeline (order in `core/ticket_orchestrator.py`). LLM failures never abort: `degraded_mode=True` + warning. `IndexNotBuilt` / `EmbeddingError` propagate. |
| ⏳ | `save_analysis(analysis: AnalysisResult) -> None` | Insert-only (`analyses` has triggers blocking UPDATE/DELETE) + events. |
| ⏳ | `get_audit_record(analysis_id: str, access: AccessContext) -> AuditRecord` | Redacts restricted evidence for unauthorised callers. `AnalysisNotFound`. |
| ⏳ | `export_audit_records(access, since=None, until=None) -> list[AuditRecord]` | Same redaction rules. |

### 4.5 Feedback, resolution, MTTR, evaluation report (Venky)

| | Signature | Behaviour / errors |
|---|---|---|
| ⏳ | `save_feedback(ticket_id: str, request: FeedbackRequest, access: AccessContext) -> FeedbackRecord` | Stores feedback + a `reviewed` event. `TicketNotFound`, `AnalysisNotFound`. |
| ⏳ | `resolve_ticket(ticket_id: str, request: ResolveRequest, access: AccessContext) -> ResolveResponse` | Records `resolved_at` (default now) + a `resolved` event. **Executes nothing, changes no external system.** `TicketNotFound`, `AnalysisNotFound`, `InvalidStateTransition`. |
| ⏳ | `calculate_mttr(period_start: datetime \| None = None, period_end: datetime \| None = None) -> MTTRReport` | Baseline (synthetic) vs assistant-supported; latency kept separate; no invented numbers. |
| ⏳ | `KeywordBaseline(tickets).search(text, top_k=10) -> list[tuple[str, float]]` | TF-IDF on the same `build_embedding_text`. |
| ⏳ | `run_evaluation(split: str = "dev", output_path: Path \| None = None) -> Path` | Consolidated Markdown report built from computed `EvaluationSection`s. |

### 4.6 Evaluation modules (each owner)

`evaluate_retrieval(examples, k_values=(1, 3, 5)) -> list[EvaluationSection]` (Prakash) · `evaluate_classification(examples) -> list[EvaluationSection]` (Pranay) · `evaluate_recommendations(examples) -> list[EvaluationSection]` (Suryashis).

---

## 5. API contracts

Base URL `http://localhost:8000` · interactive docs at `/docs` · optional header `X-API-Key`.

### 5.1 Endpoints

| Method and path | Request | Response | Calls | Owner |
|---|---|---|---|---|
| `GET /health` | – | `HealthResponse` (versions, `thresholds_calibrated`, `groq_api_key_configured`; never the key) | settings | ✅ foundation |
| `POST /api/tickets/analyze` | `AnalysisRequest {ticket: TicketInput, filters?: SearchFilters}` | `AnalysisResult` | `analyze_ticket` | Suryashis |
| `GET /api/tickets/search` | query: `q?`, `limit` (1–200, default 20), `category`, `subcategory`, `affected_service`, `assignment_group`, `environment`, `status` (repeatable), `created_from`, `created_to` (ISO-8601 **with timezone**) | `SearchResponse` | `search_tickets` | Prakash |
| `GET /api/tickets/{ticket_id}` | path: historical ticket ID | `HistoricalTicket` | `get_ticket_by_id` | Prakash |
| `POST /api/tickets/{ticket_id}/feedback` | `FeedbackRequest` | `201 FeedbackRecord` | `save_feedback` | Venky |
| `POST /api/tickets/{ticket_id}/resolve` | `ResolveRequest` | `ResolveResponse` | `resolve_ticket` | Venky |
| `GET /api/analytics/mttr` | query: `period_start?`, `period_end?` (with timezone) | `MTTRReport` | `calculate_mttr` | Venky |
| `GET /api/audit/{analysis_id}` | path: `AN-…` | `AuditRecord` | `get_audit_record` | Suryashis |

`/api/tickets/search` is declared **before** `/api/tickets/{ticket_id}`, and `ticket_id` has a strict pattern, so `search` can never be captured as an ID (covered by a test).

### 5.2 Error mapping (single place: `api/main.py`)

| Exception | HTTP | `error` |
|---|---|---|
| Pydantic/FastAPI validation | 422 | (FastAPI default) |
| `NotImplementedYet` | 501 | `not_implemented` (+ `function`, `owner`) |
| `AuthenticationFailed` | 401 | `authentication_failed` |
| `TicketNotFound` / `AnalysisNotFound` | 404 | `ticket_not_found` / `analysis_not_found` |
| `InvalidStateTransition` | 409 | `invalid_state_transition` |
| `DataValidationError` / `InsufficientEvidence` | 422 | … |
| `LLMOutputInvalid` | 502 | `llm_output_invalid` |
| `LLMUnavailable` / `IndexNotBuilt` / `EmbeddingError` | 503 | … |
| `ConfigError` / other `ResolveIQError` | 500 | … |

There is deliberately no blanket `ValueError` handler. `pydantic.ValidationError` is a `ValueError`, so such a handler would report internal bugs as client errors.

### 5.3 Examples

```bash
curl http://localhost:8000/health

curl -X POST http://localhost:8000/api/tickets/analyze -H "Content-Type: application/json" -d '{
  "ticket": {"title": "Account locked out again",
             "description": "Locked again after lunch. I changed my password on Monday.",
             "affected_service": "Windows Login", "environment": "End-user device"}}'

curl "http://localhost:8000/api/tickets/search?q=vpn%20timeout&status=Resolved&environment=Production"

curl -X POST http://localhost:8000/api/tickets/NEW-000001/feedback -H "Content-Type: application/json" \
  -d '{"analysis_id": "AN-000000000001", "target_type": "match", "target_ref": "INC-900001", "verdict": "useful"}'
```

```python
from tests.fixtures import load_sample_data, build_sample_analysis
d = load_sample_data()
d.incoming_preprocessed.embedding_text          # input for retrieval
d.retrieval_result.matches[0].ticket.ticket_id  # 'INC-900001'
d.evidence_assessment.dominant_root_cause_code  # 'PWD_CACHED_DEVICE'
build_sample_analysis().model_dump(mode="json") # full mock AnalysisResult for UI work
```

---

## 6. Access control (prototype)

| Caller | Role | Can see |
|---|---|---|
| No `X-API-Key` header | `analyst` (unauthenticated) | Normal tickets only |
| `X-API-Key = RESOLVEIQ_ANALYST_KEY` | `analyst` | Normal tickets only |
| `X-API-Key = RESOLVEIQ_SECURITY_ANALYST_KEY` | `security_analyst` | Normal + Restricted |
| Any other key | → **401** | – |

- The role always comes from the server-held key, never from a request field or a UI selector on its own.
- Restricted evidence must not appear in retrieval results, the LLM context, the UI, audit records or exports for an `analyst`.
- These are demo credentials, not production authentication (SSO/RBAC are on the roadmap).

---

## 7. Changing a contract

1. Open a PR that changes **code, this document and the fixture/test together**.
2. Name the affected owners in the PR description and get a 👍 from each.
3. Bump `SCHEMA_VERSION` in `schemas.py` for breaking model changes. Bump the `version` field of a config file when you change it.
4. Rebuild the vector index if `build_embedding_text` or `ticket_to_metadata` changes.

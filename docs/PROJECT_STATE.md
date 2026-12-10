# Project State

**Phase:** Implementation, wave 0 (common foundation) complete. **Last updated:** 2026-12-10.

## 1. Implemented (foundation)

| Area | What works now |
|---|---|
| Configuration | `taxonomy.json` (8 categories / 36 subcategories / 25 services), `priority_matrix.json` (matrix + 2 overrides), `thresholds.json` (**provisional, uncalibrated**), all loaded and validated by `core/settings.py`; env-based secrets |
| Data contracts | All shared Pydantic models in `core/schemas.py` (`contracts-v1`) with taxonomy, UTC, status/resolution and citation rules |
| Evaluation-label isolation | `issue_family_id` / `duplicate_of` only in `EvaluationLabels` + `ticket_eval_labels`; a test checks that no runtime model contains them |
| Errors | Shared exception types + one HTTP mapping |
| Access control | `core/access.py`: server-side key → role; Restricted only for `security_analyst`; unknown key → 401 |
| Database | `schema.sql` (7 tables, CHECK constraints, append-only triggers on `analyses`); `database.py` connection/transaction/UTC helpers; `init_db` |
| Shared helpers | `build_embedding_text` (index/query template), `ticket_to_metadata` (Chroma metadata contract) |
| API | FastAPI app, `/health`, all 7 contract routes wired to the service functions, `X-API-Key` handling, route-order protection |
| UI | Streamlit skeleton with API health indicator and page placeholders |
| Fixtures | `tests/fixtures/sample_data.json` + loader: 6 resolved (1 Restricted) + 2 open historical tickets, incoming ticket, classification, retrieval, evidence, validated recommendation, duplicate scenario, 2 evaluation examples, `build_sample_analysis()` |
| Tests | `tests/test_foundation.py`: **90 passed** (see §4) |

## 2. Remaining (stubs that raise `NotImplementedYet` → HTTP 501)

| Owner | Functions |
|---|---|
| Prakash | `insert_historical_tickets`, `list_history_tickets`, `get_ticket_by_id`, `get_tickets_by_ids`, `filter_tickets`, `insert_incoming_ticket`, `get_incoming_ticket`, `get_eval_labels`, `retrieve_similar_tickets`, `detect_duplicates`, `assess_evidence`, `search_tickets`, `evaluate_retrieval` |
| Suryashis | `chat_json`, `get_model_id`, `build_evidence_context`, `generate_recommendation`, `build_extractive_fallback`, `validate_citations`, `decide_action`, `analyze_ticket`, `save_analysis`, `get_audit_record`, `export_audit_records`, `evaluate_recommendations` |
| Pranay | `embed_text`, `embed_texts`, `get_collection`, `build_vector_index`, `classify_ticket`, `calculate_neighbour_vote`, `vote_to_classification`, `calculate_classification_confidence`, `calculate_priority`, `evaluate_classification` |
| Venky | `get_issue_families`, `generate_dataset`, `load_history`, `load_examples`, `validate_dataset`, `preprocess_ticket`, `KeywordBaseline`, `save_feedback`, `resolve_ticket`, `calculate_mttr`, `run_evaluation`, Streamlit pages |

Not generated yet: the synthetic dataset, the vector index, any evaluation result.

## 3. Setup and run

Requires **Python 3.10+** (foundation tested on 3.13.17, Windows).

```bash
python -m venv .venv
# Windows (Git Bash): source .venv/Scripts/activate    PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux:        source .venv/bin/activate

pip install -r requirements-foundation.txt   # light: API + tests (enough for the foundation)
pip install -r requirements.txt              # full stack: adds Groq, sentence-transformers (PyTorch), ChromaDB, Streamlit, scikit-learn

cp .env.example .env                         # then fill in GROQ_API_KEY and the demo keys

python -m pytest                             # run tests
python -m resolveiq.database.database        # create storage/resolveiq.db
uvicorn resolveiq.api.main:app --reload      # API at http://localhost:8000 (docs: /docs)
python -m streamlit run resolveiq/ui/streamlit_app.py   # UI (needs the full requirements)
```

Run every command from the project root (imports use the `resolveiq` package).

## 4. Smoke-test results (2026-12-10)

`python -m pytest` → **90 passed, 1 warning** (Starlette deprecation notice about `httpx` in `TestClient`; harmless).

Covered: every module imports; config consistency (levels, priorities, uncalibrated flag); fixtures validate and citations are verbatim; evaluation labels absent from runtime models and Chroma metadata; symmetric, label-free embedding text; schema rejections (naive datetime, unknown category, mismatched subcategory, resolved without root cause, extra fields, priority/pending rule, feedback override rule, UTC normalisation); DB schema creation, idempotency, append-only trigger, CHECK constraint, timestamp round-trip; access resolution (no key / analyst / security / invalid); `/health`; all 7 routes return 501 with the right function and owner; `/search` not shadowed; 422 on bad IDs, unknown category, naive dates, reversed periods, labels on incoming tickets; 401 on a wrong key; all 33 stubs fail explicitly.

Live check: `uvicorn` started; `GET /health` → 200; OpenAPI lists all 8 paths; `GET /api/tickets/search` → 501 `search_tickets` (owner Prakash).

The full `requirements.txt` (PyTorch, ChromaDB, Streamlit, Groq) has **not been installed or tested yet**.

## 5. Open decisions

1. **Subcategory count:** SOLUTION_DESIGN §8.2 says "34 subcategories", but its table lists 36. `taxonomy.json` follows the table (36). The design document should be corrected.
2. **Groq model ID:** default `llama-3.3-70b-versatile`. Confirm it is available on the team's Groq account; a smaller model for classification is optional.
3. **Duplicates of tickets submitted through the app:** currently, duplicates are detected only against open *historical* tickets, because incoming tickets are not indexed. Indexing open incoming tickets would make live duplicate demos possible.
4. **`GET /api/tickets/{ticket_id}`** returns historical tickets only. Incoming tickets are not exposed by ID yet.
5. **Unauthenticated access:** no key = analyst with Normal-only access. Confirm this is acceptable for the demo, or require a key for every call.
6. **Thresholds** are provisional until dev-set calibration (wave 4 / evaluation).
7. **`resolve_ticket` placement:** in `feedback_service.py` (Venky), because it records an analyst action and feeds MTTR.
8. **Full dependency install on Python 3.13 / Windows** (PyTorch, ChromaDB) is unverified. If it fails, use Python 3.11 or 3.12.

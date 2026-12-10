# Team Ownership

Each file has **one owner**, who writes it and reviews any change to it. If you need something changed in someone else's file, ask the owner, or open a PR and tag them. Function-level contracts are in [MODULE_CONTRACTS.md](MODULE_CONTRACTS.md).

## Prakash: retrieval, duplicates, evidence, persistence, search, access

| File | Responsibility |
|---|---|
| `resolveiq/database/schema.sql` | Shared SQLite schema (**changes only through Prakash**) |
| `resolveiq/database/database.py` | Connections, `init_db`, UTC timestamp helpers (foundation done) |
| `resolveiq/database/ticket_repository.py` | Historical and incoming ticket repository; evaluation-label isolation |
| `resolveiq/core/access.py` | Server-side role resolution and sensitivity rules (foundation done; maintainer) |
| `resolveiq/retrieval/similarity_search.py` | Cosine top-k with access and analyst filters |
| `resolveiq/retrieval/duplicate_detector.py` | Duplicates against open tickets |
| `resolveiq/retrieval/evidence_assessor.py` | Floor, grouping, agreement, strength, recurrence |
| `resolveiq/services/search_service.py` | FR-07 search and filtering |
| `resolveiq/eval/retrieval_evaluation.py` | Hit@K, MRR, keyword-baseline comparison, duplicate precision/recall |

## Suryashis: LLM client, RAG generation, citations, policy, API, orchestration, audit

| File | Responsibility |
|---|---|
| `resolveiq/ai/llm_client.py` | The only Groq caller (used by Pranay's classifier too) |
| `resolveiq/ai/context_builder.py` | Evidence blocks for the prompt |
| `resolveiq/ai/resolution_generator.py` | Grounded recommendation + extractive fallback |
| `resolveiq/ai/evidence_validator.py` | Citation validation, verbatim excerpts, risk flags |
| `resolveiq/policy/decision_policy.py` | Five-outcome decision rules, escalation |
| `resolveiq/core/ticket_orchestrator.py` | Plain-Python pipeline; degraded mode |
| `resolveiq/api/main.py`, `resolveiq/api/ticket_routes.py` | FastAPI app and routes (foundation skeleton done) |
| `resolveiq/services/audit_service.py` | Append-only audit records, export, redaction |
| `resolveiq/eval/recommendation_evaluation.py` | Citation validity, fallback, injection cases, human-review template |
| Final integration | Merge order, end-to-end run, demo readiness |

## Pranay: embeddings, index, classification, confidence, priority

| File | Responsibility |
|---|---|
| `resolveiq/ai/embedding_service.py` | MiniLM loading and normalised embeddings |
| `resolveiq/retrieval/vector_store.py` | Chroma collection (cosine); `ticket_to_metadata` (foundation done) |
| `resolveiq/retrieval/index_builder.py` | Index the history split; `index_version` |
| `resolveiq/ai/ticket_classifier.py` | LLM classification with taxonomy-constrained JSON |
| `resolveiq/ai/neighbour_vote.py` | k-NN vote + fallback classification |
| `resolveiq/ai/classification_confidence.py` | Confidence bands with reasons |
| `resolveiq/core/priority_engine.py` | Impact × urgency matrix + overrides |
| `resolveiq/config/priority_matrix.json` | Priority configuration (maintainer) |
| `resolveiq/eval/classification_evaluation.py` | Accuracy, macro-F1, confusion pairs, priority errors, per-band accuracy |

## Venky: dataset, preprocessing, UI, feedback, MTTR, evaluation report

| File | Responsibility |
|---|---|
| `resolveiq/data/issue_family_catalogue.py` | Issue families, including confusable ones |
| `resolveiq/data/generate_dataset.py` | Reproducible generator (fixed seed) + dataset card |
| `resolveiq/data/ticket_preprocessor.py` | `preprocess_ticket` (masking, completeness). `build_embedding_text` is a shared contract. |
| `resolveiq/data/dataset_validator.py` | Loading, validation, leakage checks |
| `datasets/` (to be created) | Generated, committed dataset files |
| `resolveiq/eval/keyword_baseline.py` | TF-IDF baseline |
| `resolveiq/ui/streamlit_app.py` | Streamlit UI (API-only, no direct DB access) |
| `resolveiq/services/feedback_service.py` | Feedback + analyst-confirmed resolution |
| `resolveiq/services/mttr_service.py` | MTTR analytics |
| `resolveiq/eval/evaluation_runner.py` | Consolidated evaluation report |
| `resolveiq/config/taxonomy.json` | Taxonomy and services list (maintainer; coordinate with Pranay) |

## Shared foundation (whole team: PR + a 👍 from every affected owner)

| File | Why it is shared |
|---|---|
| `resolveiq/core/schemas.py` | Every module's inputs and outputs |
| `resolveiq/core/settings.py`, `resolveiq/core/errors.py` | Configuration loading, error types |
| `resolveiq/config/thresholds.json` | Sections used by several owners (retrieval: Prakash; classification: Pranay; evidence and policy: Prakash + Suryashis; input: Venky) |
| `tests/fixtures/*`, `tests/test_foundation.py` | Shared mock data and contract tests |
| `requirements*.txt`, `.env.example`, `pytest.ini`, `README.md`, `docs/*` | Project-wide |

**Tests:** each owner adds their own test file, e.g. `tests/test_retrieval.py` (Prakash), `tests/test_classification.py` (Pranay), `tests/test_policy.py` (Suryashis), `tests/test_mttr.py` (Venky). This avoids merge conflicts in shared test files.

# Project State

**Phase:** the full application works end to end and is ready to submit. **Last updated:** 2026-12-10.
FR-01 to FR-09 are all implemented and verified live through the API (real SQLite, MiniLM, ChromaDB and Groq `openai/gpt-oss-120b`). Tests: **102 passed, 39 skipped, 0 failed**. Results: `reports/EVALUATION_REPORT.md`, `reports/WORKED_EXAMPLES.md`. Git handoff: `docs/FINAL_GIT_HANDOFF.md`.

## 1. Implemented

| Area | Owner | Module(s) | Status |
|---|---|---|---|
| Common foundation | all | schemas, settings, access, DB schema, API skeleton, fixtures | merged (Phase 1) |
| Priority matrix + overrides | Pranay | `core/priority_engine.py` | done, 18 tests |
| Issue-family catalogue (46 families, all 36 subcategories) | Venky | `data/issue_family_catalogue.py` | done |
| Synthetic dataset generator | Venky | `data/generate_dataset.py` | done, deterministic (seed 42) |
| Dataset validator + loaders | Venky | `data/dataset_validator.py` | done, 0 problems on the committed data |
| Preprocessing (whitespace, PII masking, completeness, embedding text) | Venky | `data/ticket_preprocessor.py` | done |
| SQLite repository + seeding | Prakash | `database/ticket_repository.py`, `database/seed.py` | done |
| Embedding service (MiniLM, CPU, cached model) | Pranay | `ai/embedding_service.py` | done |
| ChromaDB collection + index builder (cosine, safe rebuild) | Pranay | `retrieval/vector_store.py`, `retrieval/index_builder.py` | done |
| Semantic retrieval (+ resolved-only / open-only searches) | Prakash | `retrieval/similarity_search.py` | done |
| Duplicate detection | Prakash | `retrieval/duplicate_detector.py` | done |
| Evidence grouping / sufficiency | Prakash | `retrieval/evidence_assessor.py` | done |
| Search and filtering (`GET /api/tickets/search`, `GET /api/tickets/{id}`) | Prakash | `services/search_service.py` | done, verified live |
| Retrieval evaluation + dev calibration | Prakash | `eval/retrieval_evaluation.py` | done |
| Live retrieval demo (6 scenarios) | Prakash | `retrieval/retrieval_demo.py` | done |
| Groq client (JSON mode, bounded retries, timeouts) | Suryashis | `ai/llm_client.py` | done, live |
| LLM classifier (taxonomy-validated, 1 repair retry) | Pranay | `ai/ticket_classifier.py` | done, live |
| Neighbour vote + confidence bands (fallback when the LLM fails) | Pranay | `ai/neighbour_vote.py`, `ai/classification_confidence.py` | done |
| RAG context, grounded generation, extractive fallback | Suryashis | `ai/context_builder.py`, `ai/resolution_generator.py` | done, live |
| Citation validation (IDs checked against evidence, verbatim excerpts, risk flags) | Suryashis | `ai/evidence_validator.py` | done |
| Decision policy (RECOMMEND / CAUTION / ALTERNATIVES / REQUEST_INFO / ESCALATE) | Suryashis | `policy/decision_policy.py` | done |
| Orchestrator (classification in parallel with retrieval; 2 LLM calls per ticket) | Suryashis | `core/ticket_orchestrator.py` | done, live |
| Audit (append-only, redacted by access level) + all API routes | Suryashis | `services/audit_service.py`, `api/main.py` | done, live |
| Feedback + analyst-confirmed resolve, MTTR (synthetic baseline labelled) | Venky | `services/feedback_service.py`, `services/mttr_service.py` | done, live |
| Streamlit UI (analyse, search, MTTR, audit), calls the API | Venky | `ui/streamlit_app.py` | done, started against the live API |
| TF-IDF baseline | Venky | `eval/keyword_baseline.py` | done (test Hit@1 0.84 vs semantic 0.99) |
| Classification / recommendation evaluation | Pranay / Suryashis | `eval/classification_evaluation.py`, `eval/recommendation_evaluation.py` | code written, **not run** (Groq free-tier limits) |
| Live worked examples, bootstrap, Dockerfiles | Suryashis / Prakash | `eval/worked_examples.py`, `bootstrap.py`, `deploy/` | worked examples + bootstrap verified; Dockerfiles not built |

## 2. Data, storage and index (actual numbers)

| Item | Value |
|---|---|
| History tickets | **1,800** (1,620 Resolved/Closed; 180 Open/In Progress; 112 Restricted security tickets) |
| Issue families / categories / subcategories | 46 / 8 / 36 |
| Open duplicate clusters | 8 (14 `duplicate_of` links), all in the 48 h before the reference time `2026-12-10T09:00:00Z` |
| Evaluation examples | dev 106, test 106, special 36 (never indexed, never stored as history) |
| Dataset validation | `python -m resolveiq.data.dataset_validator` → **0 problems** (IDs, taxonomy, priority = matrix + overrides, UTC, status/resolution rules, duplicate links, label isolation, PII patterns, exact/near-duplicate leakage, dev/test overlap) |
| SQLite (`storage/resolveiq.db`) | **1,800** historical tickets + 1,800 label rows; `dataset_checksum` stored in `schema_meta` |
| ChromaDB (`storage/chroma`, collection `resolveiq_tickets`) | **1,800** vectors, 384-dim, L2-normalised, cosine space, `index_version idx-009fa37f8cce6d45`; IDs identical to SQLite; persists across restarts |

Details and limitations of the data: `datasets/dataset_card.md`.

## 3. Retrieval evaluation (actual results)

Reproduce with `python -m resolveiq.eval.retrieval_evaluation --split {dev|test|special}`. Raw JSON is in `reports/`.
Relevance = same gold issue family. Retrieval is measured on the Resolved/Closed search with security-analyst access. Access rules are measured separately.

| Metric | dev (n) | test (n) | special (n) |
|---|---|---|---|
| Hit@1 / Hit@3 / Hit@5 | 0.98 / 0.99 / 0.99 (100) | 0.99 / 0.99 / 0.99 (100) | 0.94 / 1.00 / 1.00 (16) |
| Precision@5 (= capped Recall@5) | 0.964 | 0.970 | 0.912 |
| MRR@5 | 0.985 | 0.990 | 0.958 |
| Familiar tickets with sufficient evidence | 0.95 (100) | 0.98 (100) | 0.94 (16) |
| Dominant root cause = gold (when evidence exists) | 0.989 | 0.980 | 0.933 |
| Unfamiliar tickets with evidence (lower is better) | 0 / 6 | 0 / 6 | 0 / 12 |
| Duplicate detection P / R / F1 | 0.905 / 1.00 / 0.95 (19 gold) | 0.941 / 0.80 / 0.865 (20 gold) | 1 false positive, 0 gold |
| Restricted tickets returned to analysts | 0 | 0 | 0 |
| TF-IDF keyword baseline | not run (Venky, later phase) | | |

**Read these numbers with care.** The text is generated from templates, so it is cleaner than real tickets, and the scores are optimistic. Dev and test each use one held-out wording per family. The test split was run once, after calibration, and was not used for tuning.

### Threshold calibration (dev split only), `thresholds.json` version `dev-calibrated-1`

| Threshold | Before | Now | How it was chosen |
|---|---|---|---|
| `evidence_floor` | 0.45 | **0.575** | Maximum Youden J (familiar-with-evidence minus unfamiliar-with-evidence) on dev: J = 0.95. On dev, unfamiliar top-1 similarity is at most 0.56 and familiar best-relevant similarity is 0.58 or more for 95% of examples. |
| `duplicate_threshold` | 0.80 | **0.525** | Maximum F1 on dev; ties (0.40–0.525) resolved to the higher value. 0.80 detected **no** paraphrased duplicates (F1 0). |
| all others | – | unchanged | **Uncalibrated policy values.** Dev data does not discriminate them: evidence precision stays flat at about 0.97 for floors from 0.40 to 0.75. |

`calibrated` stays `false`, because only two thresholds are calibrated and the samples are small: 6 unfamiliar dev negatives and 19 gold duplicates.

## 4. Live smoke test (real MiniLM + ChromaDB + SQLite, no mocks)

`python -m resolveiq.retrieval.retrieval_demo` (output saved in `reports/retrieval_demo_output.txt`):

| # | Scenario | Result |
|---|---|---|
| 1 | Known recurring incident (account lockout) | Top 5 all `PWD_CACHED_DEVICE` (0.89–0.90); Strong, Consistent, recurrence 5 |
| 2 | Paraphrased incident ("remote access program never finishes linking up") | Top 5 all `VPN_CLIENT_OUTDATED` (0.63–0.64); **Weak** (below the 0.65 strong bar), Consistent |
| 3a | Certificate warning on one laptop | `DEVICE_CLOCK_WRONG` (0.84–0.86); Strong, Consistent |
| 3b | Certificate warning for **all** staff on HR Portal | ⚠ Mostly `DEVICE_CLOCK_WRONG` (0.78–0.82); correct `SERVER_CERT_EXPIRED` only as a 19% minority group. **Known limitation** (see §7). |
| 4 | Duplicate of open outage ("team cannot send any email", Outlook, Production) | Duplicates **INC-101799** (0.720, 3.3 h) and **INC-101786** (0.716, 15.7 h); evidence `MAIL_SERVICE_OUTAGE`, Strong |
| 5 | Unfamiliar (smart whiteboard) | Best match 0.29: no evidence → insufficient |
| 6 | Phishing ticket, analyst vs security analyst | Analyst: 0 Restricted results, no evidence. Security analyst: Restricted `PHISHING_REPORTED` evidence (0.80–0.84). |

Live API (`uvicorn`): `/health` 200; semantic `/api/tickets/search?q=...` returns scored hits; filters (status, service, date range) work; `/api/tickets/INC-100004` (Restricted) returns 404 to an analyst; `/search` is not shadowed by `/{ticket_id}`.

## 5. Tests

`python -m pytest` → **123 passed, 18 skipped**. The skips are foundation "stub fails explicitly" checks for functions that are now implemented. All tests run on temporary storage (`tests/conftest.py`); `live_index` tests use the real index and DB read-only and skip if they are not built.

| File | Owner | Covers |
|---|---|---|
| `tests/test_priority_engine.py` | Pranay | all 9 matrix cells, overrides, pending cases |
| `tests/test_dataset.py` | Venky | catalogue coverage, reproducibility, validity, leakage detection, PII masking, completeness, query/index text symmetry |
| `tests/test_repository.py` | Prakash | atomic insert, round-trip/UTC, restricted = not found, filters + SQL-injection value, incoming IDs + events, label isolation, idempotent seeding |
| `tests/test_embeddings_index.py` | Pranay | 384-d normalised embeddings, missing index, build/persist/rebuild/query on a temporary index |
| `tests/test_retrieval.py` | Prakash | duplicate rules, evidence rules, Chroma `where`, browse search, API lookup/404/security key, **5 live tests** on the real index |

## 6. Commands

```bash
source .venv/Scripts/activate                       # Python 3.13.17 (Windows) works; see §8
python -m resolveiq.data.generate_dataset           # datasets/*.jsonl + manifest + card (seed 42, byte-identical)
python -m resolveiq.data.dataset_validator          # expect: Dataset valid: 0 problems.
python -m resolveiq.database.seed                   # SQLite; re-run = no-op; --reset replaces history
python -m resolveiq.retrieval.index_builder         # ChromaDB index (about 2 min on CPU), safe rebuild
python -m resolveiq.retrieval.retrieval_demo        # live 6-scenario smoke test
python -m resolveiq.eval.retrieval_evaluation --split dev --calibrate
python -m pytest
uvicorn resolveiq.api.main:app --reload             # /docs
```

## 7. Known limitations

1. **Scope blindness (scenario 3b).** MiniLM similarity barely separates "only my laptop" from "every user". Similar-symptom tickets with a different scope can retrieve the wrong root cause with high similarity and "Consistent" agreement. Options for Phase 3, to be evaluated on dev and not tuned to the demo:
   - The context builder shows each evidence ticket's service and environment next to the incoming ticket's, so the LLM and the analyst can see the mismatch.
   - A same-service tie-break in ranking.
   - A scope keyword feature.
2. **Duplicate false positives across different issues on the same service.** For example, a Jira SSO failure was flagged against the open "Jira is down" outage (2 on dev, 1 on test, 1 on special). They are shown as *potential* duplicates for the analyst to confirm. Raising the threshold to 0.60 removes them on dev but loses 32% of true duplicates.
3. **Duplicates only against seeded open history.** Tickets submitted through the app are stored in `incoming_tickets` but not indexed, so two live submissions cannot match each other.
4. **Synthetic data.** Template wording, one root cause per family, and gold impact/urgency taken as the family's modal value. See `datasets/dataset_card.md`.
5. **Small calibration samples:** 6 unfamiliar dev negatives and 19 gold duplicates. The thresholds are starting values.
6. `GET /api/tickets/{ticket_id}` serves historical tickets only.
7. The LLM still proposes a category for vague tickets; confidence is Low and the decision is REQUEST_INFO, so no recommendation is shown.
8. The first request after startup waits for the MiniLM warm-up (about 20-60 s). Later analyses take 3-8 s.
9. Demo access keys (security analyst) are static shared secrets, not real authentication.

## 8. Environment (verified 2026-12-10)

Python 3.13.17 on Windows. torch 2.11.0, sentence-transformers 5.2.2, transformers 5.0.0, chromadb 1.5.9, groq 1.7.0, streamlit 1.68.0, scikit-learn 1.8.0 all import. A real MiniLM embedding returns a 384-d unit vector; the model loads from the local HF cache (`local_files_only` first).
**Groq:** the default model is now `openai/gpt-oss-120b`, because `llama-3.3-70b-versatile` is retired. The free tier allows 8k tokens/min and 1k requests/day, and one analysis uses about 3.2k tokens, so about 2 tickets/min.

## 9. Files by owner

See `docs/FINAL_GIT_HANDOFF.md`. Implementation was AI-assisted (Claude Code); each owner reviews, tests and commits their own files.

## 10. Remaining

- Run the classification and recommendation evaluations on a paced sample (about 38 tickets, about 20 min on the Groq free tier).
- Build and test the Dockerfiles.
- Index incoming tickets so live submissions can be detected as duplicates of each other.
- Scope-mismatch mitigation (§7.1).

## 11. Open decisions

1. **Duplicate threshold trade-off:** 0.525 (dev max F1, some cross-issue false positives) or 0.60 (dev precision 1.0, recall 0.68).
2. **Unauthenticated access** = analyst, Normal tickets only. A real deployment needs real authentication.
3. **Subcategory count:** SOLUTION_DESIGN §8.2 says 34; the taxonomy has 36.

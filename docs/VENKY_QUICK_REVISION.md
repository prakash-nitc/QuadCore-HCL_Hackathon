# Venky: quick revision (dataset, preprocessing, feedback, MTTR, UI, baseline)

## 1. What I built
- Reproducible synthetic dataset: 1,800 history tickets, 46 issue families, 8 categories and 36 subcategories, seed 42, plus dev/test/special evaluation splits.
- Dataset validator, preprocessing (whitespace, PII masking, completeness).
- Feedback and analyst-confirmed resolve, MTTR analytics.
- Streamlit UI calling the API, TF-IDF keyword baseline, evaluation report.

## 2. Key files and functions
- `data/issue_family_catalogue.py`: families (symptoms, root causes, steps, confusable pairs)
- `data/generate_dataset.py`: `generate_dataset` (fixed reference time, 90% resolved, open duplicate clusters, held-out wording for evaluation)
- `data/dataset_validator.py`: `validate_dataset` (unique IDs, taxonomy, priority matrix, UTC, status/resolution consistency, label isolation, leakage)
- `data/ticket_preprocessor.py`: `preprocess_ticket`, `mask_pii`, `build_embedding_text`, `assess_completeness`
- `services/feedback_service.py`: `save_feedback`, `resolve_ticket`
- `services/mttr_service.py`: `calculate_mttr`
- `ui/streamlit_app.py`: pages for Analyse, Search, MTTR and Audit (all through httpx to the API)
- `eval/keyword_baseline.py`: `KeywordBaseline` (TF-IDF, 1–2 grams)

## 3. Execution flow
1. **Generate:** pick a family, paraphrase symptoms from templates, derive priority from the matrix, set timestamps and status. Evaluation splits use held-out templates.
2. **Validate:** check the rules above.
3. **Seed and index:** done by the bootstrap.
4. **UI:** the analyst submits a ticket → `POST /api/tickets/analyze` → the decision banner, classification, duplicates, recommendation with citations and similar incidents are shown → feedback (useful/incorrect/unresolved) → resolve, which records `resolved_at` → MTTR.

## 4. AI concepts
Synthetic data with paraphrase and confusable families; preventing train/test leakage; PII masking before embedding and the LLM; a keyword baseline to justify semantic search; human-in-the-loop feedback.

## 5. Design justifications
- **Synthetic data** because there's no public dataset with linked root causes and resolutions, and none containing private data. A seed makes it reproducible.
- **Evaluation labels** (`issue_family_id`, `duplicate_of`) are stored in a separate table and never used at runtime.
- **MTTR = mean(resolved_at − created_at)**, kept separate from recommendation latency. The synthetic baseline is labelled as such.
- **The UI holds no Groq key.** It talks only to the API; a role selector alone is not authentication.

## 6. Likely questions
1. *Why synthetic data?* Realistic linked fields, no PII, reproducible, labelled for evaluation.
2. *How is leakage prevented?* Held-out templates, plus exact and near-duplicate checks between history and evaluation splits.
3. *What's masked?* Emails, IPv4 addresses and phone numbers (regex). Error codes and service names are kept.
4. *How is MTTR calculated?* Mean hours from created to analyst-confirmed resolved, by priority and category. The baseline is synthetic history (n=1,620, mean 56.47 h).
5. *Have you shown an MTTR improvement?* No. Assisted MTTR comes from a few demo tickets; it isn't a measured improvement.
6. *Latency vs resolution time?* Latency is the system's analysis time (seconds); MTTR is the full human resolution time (hours).
7. *Keyword baseline result?* On test (n=100), TF-IDF Hit@1 is 0.84 vs 0.99 for semantic search.
8. *What does feedback do?* It's stored with the analysis and appears in the audit record. Future use: threshold re-tuning and finding weak families. No automatic retraining.
9. *Resolve endpoint?* It records the timestamp only; it executes no remediation and touches no ITSM system. A second resolve returns 409.
10. *Dataset size?* 1,800 history (1,620 resolved, 180 open, 112 Restricted); dev 106, test 106, special 36.

## 7. Limitations
- Template wording and one root cause per family make the data cleaner than real tickets.
- The MTTR comparison is illustrative only.
- The UI is functional, not polished.

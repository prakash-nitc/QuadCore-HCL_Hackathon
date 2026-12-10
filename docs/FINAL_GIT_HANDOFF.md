# Final Git handoff

All code was produced in one Claude Code session (AI-assisted) on Prakash's machine, on branch `phase2/retrieval-pipeline`, and is **not committed**. Each member reviews, tests and commits their own files with their own git identity. Never commit `.env`, `.venv/`, `storage/` (SQLite + Chroma), `reports/eval_runs/`, or model caches. All of these are git-ignored.

Commit message suffix for every commit: `AI-assisted (Claude Code); reviewed and tested by <name>`.

## Files by owner

**Prakash**: persistence, retrieval, duplicates, evidence, search, retrieval eval
`resolveiq/database/ticket_repository.py`, `resolveiq/database/seed.py`, `resolveiq/retrieval/similarity_search.py`, `resolveiq/retrieval/duplicate_detector.py`, `resolveiq/retrieval/evidence_assessor.py`, `resolveiq/retrieval/retrieval_demo.py`, `resolveiq/services/search_service.py`, `resolveiq/eval/retrieval_evaluation.py`, `resolveiq/config/thresholds.json`, `resolveiq/bootstrap.py`, `tests/test_repository.py`, `tests/test_retrieval.py`, `reports/retrieval_{dev,test,special}.json`, `reports/retrieval_demo_output.txt`
Test: `python -m pytest tests/test_repository.py tests/test_retrieval.py`

**Pranay**: priority, embeddings, Chroma index, classifier, neighbour vote, confidence
`resolveiq/core/priority_engine.py`, `resolveiq/ai/embedding_service.py`, `resolveiq/retrieval/vector_store.py`, `resolveiq/retrieval/index_builder.py`, `resolveiq/ai/ticket_classifier.py`, `resolveiq/ai/neighbour_vote.py`, `resolveiq/ai/classification_confidence.py`, `resolveiq/eval/classification_evaluation.py`, `tests/test_priority_engine.py`, `tests/test_embeddings_index.py`
Test: `python -m pytest tests/test_priority_engine.py tests/test_embeddings_index.py`

**Suryashis**: LLM client, RAG context, generation, citations, policy, orchestrator, API, audit
`resolveiq/ai/llm_client.py`, `resolveiq/ai/context_builder.py`, `resolveiq/ai/resolution_generator.py`, `resolveiq/ai/evidence_validator.py`, `resolveiq/policy/decision_policy.py`, `resolveiq/core/ticket_orchestrator.py`, `resolveiq/services/audit_service.py`, `resolveiq/api/main.py`, `resolveiq/eval/recommendation_evaluation.py`, `resolveiq/eval/pipeline_runs.py`, `resolveiq/eval/worked_examples.py`, `reports/WORKED_EXAMPLES.md`, `reports/worked_examples.json`, `deploy/Dockerfile`
Test: start the API, then `python -m resolveiq.eval.worked_examples`

**Venky**: dataset, preprocessing, validation, feedback, MTTR, Streamlit, TF-IDF baseline
`resolveiq/data/issue_family_catalogue.py`, `resolveiq/data/generate_dataset.py`, `resolveiq/data/ticket_preprocessor.py`, `resolveiq/data/dataset_validator.py`, `datasets/` (all), `resolveiq/services/feedback_service.py`, `resolveiq/services/mttr_service.py`, `resolveiq/ui/streamlit_app.py`, `resolveiq/eval/keyword_baseline.py`, `tests/test_dataset.py`, `deploy/Dockerfile.ui`, `reports/EVALUATION_REPORT.md`
Test: `python -m pytest tests/test_dataset.py`, then run the Streamlit app

**Shared** (Prakash commits these first, as repo owner)
`README.md`, `.env.example`, `.gitignore`, `.dockerignore`, `resolveiq/core/settings.py`, `docs/` (all), `tests/conftest.py`, `tests/test_foundation.py`

## Option A (recommended): one patch per member, individual commits

Prakash has already generated the patches in `.handoff/` (git-ignored): `final_shared.patch`, `final_venky.patch`, `final_pranay.patch`, `final_prakash.patch`, `final_suryashis.patch`. Send each member their own patch through the team chat.

Apply in this order, on one shared integration branch. Each member does this on their own machine:

```bash
git fetch origin && git checkout -b final/integration origin/main      # first person only; later: git checkout final/integration && git pull
git apply --whitespace=nowarn final_<name>.patch
python -m pytest -q                       # review and test your files; improve if needed
git add <your files from the list above>
git commit -m "feat(<area>): <what> - AI-assisted (Claude Code); reviewed and tested by <name>"
git push -u origin final/integration
```

Order: **Prakash (shared) → Venky → Pranay → Prakash (own) → Suryashis**. Each member runs `git pull` before applying their patch. Tests in between may fail because of cross-imports. Run the full `python -m pytest` after Suryashis's commit, then open one PR `final/integration → main` and merge it.

## Option B (deadline fallback): Prakash commits per-owner groups

If teammates can't commit in time, Prakash commits one group per owner with his own identity (authors are not changed). Each message names the module owner:

```bash
git checkout -b final/integration
source storage/owners.sh   # defines $SHARED $VENKY $PRANAY $PRAKASH $SURYASHIS
git add $SHARED    && git commit -m "chore: shared config/docs - AI-assisted (Claude Code)"
git add $VENKY     && git commit -m "feat(data,ui,mttr): Venky's modules - AI-assisted (Claude Code)"
git add $PRANAY    && git commit -m "feat(classification,index): Pranay's modules - AI-assisted (Claude Code)"
git add $PRAKASH   && git commit -m "feat(retrieval,db): Prakash's modules - AI-assisted (Claude Code)"
git add $SURYASHIS && git commit -m "feat(rag,api,audit): Suryashis's modules - AI-assisted (Claude Code)"
git status --short   # must show nothing except ignored files
git push -u origin final/integration     # then open a PR into main
```

Each member can then improve their own module in follow-up commits on their own branch (`<name>/<task>`).

# Integration Guide

How four people build ResolveIQ in parallel without blocking or overwriting each other. The general Git workflow is in [CONTRIBUTING.md](../CONTRIBUTING.md); ownership is in [TEAM_OWNERSHIP.md](TEAM_OWNERSHIP.md).

## 1. Branches

`main` is protected (PRs only). One short-lived branch per task, named `<name>/<task>`:

| Member | Example branches |
|---|---|
| Prakash | `prakash/repository`, `prakash/similarity-search`, `prakash/evidence-duplicates`, `prakash/search-api` |
| Suryashis | `suryashis/llm-client`, `suryashis/decision-policy`, `suryashis/rag-generation`, `suryashis/orchestrator` |
| Pranay | `pranay/embeddings`, `pranay/priority-engine`, `pranay/index-builder`, `pranay/classifier` |
| Venky | `venky/dataset-generator`, `venky/preprocessor`, `venky/streamlit-ui`, `venky/mttr-feedback` |

## 2. Daily loop

```bash
git checkout main && git pull
git checkout -b yourname/task
# ... implement against fixtures (tests/fixtures), not against teammates' unfinished code ...
python -m pytest                     # all tests must pass before a PR
git add <your files> && git commit -m "feat(retrieval): cosine top-k with access filter"
git fetch origin && git rebase origin/main
git push -u origin yourname/task     # then open a PR into main
```

- **Touch only files you own.** For a shared file, open a separate small PR and tag the affected owners.
- **Never commit** `.env`, `storage/`, `.venv/` or API keys. Datasets go in `datasets/` (committed on purpose, by Venky).
- Merge small PRs often. Don't sit on a branch for the whole session.

## 3. How to develop without waiting for others

Every function's inputs exist as **validated fixtures**:

| You build | Use these fixture inputs |
|---|---|
| Retrieval / duplicates / evidence (Prakash) | `d.incoming_preprocessed`, `d.history`, `d.duplicate_preprocessed`, `d.duplicate_retrieval_result`, `d.expected_duplicate_ids`; check `assess_evidence(d.retrieval_result)` against `d.evidence_assessment` |
| Classifier / vote / confidence / priority (Pranay) | `d.incoming_preprocessed`, `d.retrieval_result`, `d.classification_result` |
| Generator / validator / policy (Suryashis) | `d.incoming_preprocessed`, `d.evidence_assessment`, `d.recommendation_result` (validated example) |
| UI / feedback / MTTR (Venky) | `build_sample_analysis()` for rendering; `d.labelled_history` for MTTR baseline maths |

Where a dependency is still a stub, use `monkeypatch` in your tests (e.g. patch `embedding_service.embed_text` with a fake vector function), rather than editing the other module.

## 4. Module dependencies

```mermaid
flowchart LR
    subgraph V["Venky"]
        GEN[generate_dataset] --> VAL[dataset_validator]
        PRE[preprocess_ticket]
        UI[streamlit_app]
        FB[feedback / resolve]
        MT[mttr_service]
        KB[keyword_baseline]
    end
    subgraph P["Prakash"]
        REPO[ticket_repository]
        SIM[similarity_search]
        DUP[duplicate_detector]
        EVI[evidence_assessor]
        SRCH[search_service]
    end
    subgraph N["Pranay"]
        EMB[embedding_service]
        IDX[index_builder]
        CLS[ticket_classifier]
        VOTE[neighbour_vote]
        CONF[confidence]
        PRI[priority_engine]
    end
    subgraph S["Suryashis"]
        LLM[llm_client]
        CTX[context_builder]
        RG[resolution_generator]
        EV[evidence_validator]
        POL[decision_policy]
        ORC[orchestrator]
        API[FastAPI]
        AUD[audit_service]
    end
    VAL --> REPO
    REPO --> IDX
    EMB --> IDX
    EMB --> SIM
    IDX --> SIM
    REPO --> SIM
    SIM --> DUP & EVI & VOTE & SRCH
    LLM --> CLS & RG
    CLS --> CONF
    VOTE --> CONF
    EVI --> CTX --> RG --> EV --> POL
    PRE --> ORC
    CLS & PRI & CONF & SIM & DUP & EVI & POL & AUD --> ORC
    ORC --> API
    SRCH & FB & MT & AUD --> API
    API --> UI
```

## 5. Merge sequence

| Wave | Goal | PRs (all can merge independently within a wave) |
|---|---|---|
| **0** | Foundation | This PR: schemas, config, DB schema, stubs, API skeleton, fixtures, docs |
| **1** | Pure logic + data (no cross-dependencies) | Venky: catalogue + generator + validator + `datasets/` · Pranay: `embedding_service`, `priority_engine` · Prakash: `ticket_repository` · Suryashis: `llm_client`, `decision_policy` |
| **2** | Index + retrieval + AI components | Pranay: `vector_store`, `index_builder`, `classify_ticket`, `neighbour_vote`, confidence · Prakash: `similarity_search`, `duplicate_detector`, `evidence_assessor`, `search_service` · Suryashis: `context_builder`, `resolution_generator`, `evidence_validator`, `audit_service` · Venky: `preprocess_ticket`, `feedback_service`, `mttr_service`, UI against mock data |
| **3** | Integration | Suryashis: `analyze_ticket` + API wired end-to-end · Venky: UI wired to the live API · Everyone: fix contract mismatches found |
| **4** | Evaluation + demo | Each owner: their `eval/*` module · Venky: `evaluation_runner` + report · Suryashis: demo scenarios run, worked examples exported |

**Checkpoint after every wave:** `main` passes `python -m pytest`, `/health` responds, and nothing previously working is broken.

## 6. End-to-end bring-up order (once wave 2 is merged)

```bash
python -m resolveiq.data.generate_dataset          # datasets/*.jsonl (Venky)
python -m resolveiq.data.dataset_validator         # 0 problems expected (Venky)
python -m resolveiq.database.seed                  # history -> SQLite, idempotent; --reset to replace (Prakash)
python -m resolveiq.retrieval.index_builder        # Chroma index from history (Pranay)
python -m resolveiq.retrieval.retrieval_demo       # live retrieval smoke test, 6 scenarios (Prakash)
uvicorn resolveiq.api.main:app --reload            # API (Suryashis)
python -m streamlit run resolveiq/ui/streamlit_app.py   # UI (Venky)
python -m resolveiq.eval.evaluation_runner         # evaluation report (Venky)
```

A one-command `scripts/bootstrap` that runs the first four steps can be added in wave 3. It is not part of the foundation.

# ResolveIQ

**Intelligent IT Ticket Analysis and Resolution Assistant**
Team QuadCore · HCLTech Future Ready AI Engineer Hackathon

> **Status: Implementation, wave 0.** The common foundation is in place: shared schemas, configuration, database schema, API skeleton, mock fixtures and module contracts. The individual modules are being built in parallel. Current state: [docs/PROJECT_STATE.md](docs/PROJECT_STATE.md).

---

## The problem

Enterprise IT service desks receive large volumes of tickets: access problems, application failures, connectivity and configuration issues, and recurring incidents. Analysts triage them by hand. They read each ticket, classify it, set its priority, search for similar past cases and work out a fix. Several things go wrong:

- **Search is keyword-based**, so a ticket that describes a known problem in different words isn't found.
- **Triage depends on the analyst**, so categories and priorities are inconsistent and tickets get misrouted.
- **Duplicate tickets** during an outage are worked in parallel.
- **Knowledge from past fixes** sits in free-text resolution notes and is rarely reused.

All of this drives up **Mean Time to Resolve (MTTR)**, a key service-management measure.

## The solution

ResolveIQ is an **analyst-facing assistant**. For each incoming ticket, it:

1. **Classifies** the ticket into a defined taxonomy (category and subcategory) and derives its **priority** from impact × urgency.
2. **Finds similar resolved tickets** by meaning rather than keywords, and flags **potential duplicates** of tickets that are still open.
3. **Recommends resolution paths** built only from that historical evidence. Every path cites its source tickets, with an excerpt and the reason it applies.
4. **Decides openly** whether to *recommend*, *ask for more information* or *escalate*, and shows the reasons.
5. **Records everything**: an audit trail, the analyst's feedback (useful, incorrect or unresolved) and the timestamps needed to measure MTTR.

ResolveIQ **recommends; it never acts on its own.** It does not run fixes, close tickets or change systems. The analyst always makes the decision.

### Guiding principle

> **AI interprets language and drafts. Deterministic code decides, calculates, validates and records.**

The LLM is used for understanding ticket text and writing recommendations from evidence. Priority, citation checks, confidence rules, access control, audit and MTTR are plain, testable code.

---

## How it meets the requirements

| ID | Requirement | How ResolveIQ handles it |
|----|-------------|--------------------------|
| FR-01 | Ticket classification | LLM classification limited to a fixed taxonomy and validated by schema. Priority comes from an impact × urgency matrix. Confidence comes from whether the LLM agrees with a vote among the most similar past tickets. |
| FR-02 | Duplicate and similarity detection | Semantic embeddings + cosine similarity over historical tickets. Open tickets with the same service are flagged as duplicates. |
| FR-03 | Resolution recommendation | Retrieval-augmented generation that uses only resolved historical tickets as evidence |
| FR-04 | Evidence and traceability | The LLM cites ticket IDs only. Code checks each ID and pulls the excerpt from the database, so citations can't be invented. |
| FR-05 | Confidence and fallback | Four separate confidence indicators feed explicit decision rules. No resolution is generated without supporting evidence. |
| FR-06 | Analyst feedback | Each match and recommendation can be marked useful, incorrect or unresolved |
| FR-07 | Search and filtering | Filter by application, category, date, status, assignment group and environment |
| FR-08 | Audit-friendly output | One append-only audit record per analysis: input, classification, evidence, recommendation, reviewer decision, model and threshold versions |
| FR-09 | MTTR measurement | Creation, recommendation and resolution timestamps; MTTR compared with a clearly labelled manual baseline |

Full details are in **[SOLUTION_DESIGN.md](SOLUTION_DESIGN.md)**.

---

## Architecture overview

```mermaid
flowchart LR
    U(["Analyst"]) --> UI["Streamlit UI"]
    UI --> API["FastAPI"]
    API --> V["Validate input"]
    V --> C["Classify<br/>LLM + priority matrix"]
    V --> R["Retrieve similar tickets<br/>MiniLM + ChromaDB"]
    R --> E["Assess evidence<br/>sufficiency, agreement, duplicates"]
    E --> G["Recommend<br/>LLM, evidence only"]
    G --> CHK["Validate citations"]
    C --> D["Decision policy"]
    CHK --> D
    D --> A[("SQLite<br/>audit, feedback, timestamps")]
    C -.-> L["Groq LLM"]
    G -.-> L
```

| Layer | Technology | Purpose |
|-------|------------|---------|
| Interface | Streamlit | Analyse, search, review, MTTR and audit views |
| API | FastAPI + Pydantic | Typed endpoints and schema validation |
| LLM | Groq API (official Python SDK) | Classification and evidence-based recommendation |
| Embeddings | Sentence-Transformers `all-MiniLM-L6-v2` | Local semantic embeddings |
| Vector store | ChromaDB (cosine) | Similarity search with metadata filters |
| Database | SQLite | Tickets, audit trail, feedback, timestamps |
| Quality | pytest + evaluation scripts | Unit tests for rule-based code; metrics for AI components |

The orchestration is plain Python. There is deliberately no LangChain, LangGraph, multi-agent setup or fine-tuning; the reasons are in the design document, §15 and §19.

---

## Data

The project will use a **reproducible synthetic dataset**: about 1,800 historical tickets plus about 200 labelled evaluation tickets, generated by a Python script with a fixed random seed. Key properties:

- Tickets are built from a catalogue of realistic **issue families**, including families that have *similar symptoms but different causes*.
- Evaluation tickets use **wording held out from the generated history**, so they don't leak into it.
- **No real personal or enterprise data** is used. All labels, root causes and timestamps are synthetic, and a dataset card states this.

---

## Project roadmap

| Phase | Scope | Status |
|-------|-------|--------|
| 0 | Repository and team workflow setup | ✅ Done |
| 1–2 | Problem analysis, solution design ([SOLUTION_DESIGN.md](SOLUTION_DESIGN.md)) and design checkpoint | ✅ Design phase complete |
| 3 | Implementation: common foundation (wave 0) | ✅ Done |
| 3 | Implementation: modules, integration (waves 1–3) | 🔄 In progress |
| 4 | Evaluation report, worked examples, final README | ⏳ Planned |

---

## Repository structure

```
.
├── resolveiq/                 # Application package
│   ├── config/                # taxonomy.json, priority_matrix.json, thresholds.json (single source of truth)
│   ├── core/                  # schemas, settings, errors, access, priority engine, orchestrator
│   ├── database/              # schema.sql, connection helpers, ticket repository
│   ├── data/                  # issue families, dataset generator, preprocessor, validator
│   ├── ai/                    # LLM client, embeddings, classifier, neighbour vote, confidence, RAG, citation validator
│   ├── retrieval/             # vector store, index builder, similarity search, duplicates, evidence
│   ├── policy/                # decision policy
│   ├── services/              # search, audit, feedback, MTTR
│   ├── api/                   # FastAPI app and routes
│   ├── ui/                    # Streamlit app
│   └── eval/                  # baselines and evaluation scripts
├── tests/                     # pytest suite + shared fixtures (tests/fixtures)
├── docs/                      # contracts, ownership, integration guide, project state
├── SOLUTION_DESIGN.md
├── requirements.txt           # full stack
├── requirements-foundation.txt# light subset (API + tests)
└── .env.example
```

## Getting started

**Status:** the full application works end to end. Tests: 102 passed, 39 skipped, 0 failed. Results: [reports/EVALUATION_REPORT.md](reports/EVALUATION_REPORT.md), worked examples: [reports/WORKED_EXAMPLES.md](reports/WORKED_EXAMPLES.md).

```bash
python -m venv .venv && source .venv/Scripts/activate   # Windows Git Bash (macOS/Linux: .venv/bin/activate); Python 3.12/3.13
pip install -r requirements.txt
cp .env.example .env                                     # set GROQ_API_KEY (server-side only) and RESOLVEIQ_SECURITY_ANALYST_KEY
python -m resolveiq.bootstrap                            # dataset (if missing) -> SQLite seed -> Chroma index; idempotent
uvicorn resolveiq.api.main:app --port 8000               # API + Swagger: http://localhost:8000/docs
RESOLVEIQ_API_URL=http://localhost:8000 python -m streamlit run resolveiq/ui/streamlit_app.py   # UI: http://localhost:8501
python -m pytest                                         # tests
python -m resolveiq.eval.retrieval_evaluation --split test   # retrieval metrics (no LLM)
python -m resolveiq.eval.worked_examples                 # live worked examples (API must be running)
```

Individual steps: `python -m resolveiq.data.generate_dataset`, `python -m resolveiq.database.seed`, `python -m resolveiq.retrieval.index_builder`.

**Deployment:** `deploy/Dockerfile` (API: runs bootstrap and then uvicorn; set `GROQ_API_KEY` and `RESOLVEIQ_SECURITY_ANALYST_KEY` as server secrets) and `deploy/Dockerfile.ui` (Streamlit; set `RESOLVEIQ_API_URL`, no Groq key). Both build from the repo root. The Dockerfiles have not been built or tested yet. The local run above is the verified demo path.

Details and current limitations: [docs/PROJECT_STATE.md](docs/PROJECT_STATE.md).

## Team documents

| Document | Purpose |
|---|---|
| [docs/MODULE_CONTRACTS.md](docs/MODULE_CONTRACTS.md) | Exact shared interfaces, API contracts, error mapping, access rules |
| [docs/TEAM_OWNERSHIP.md](docs/TEAM_OWNERSHIP.md) | Who owns which file |
| [docs/INTEGRATION_GUIDE.md](docs/INTEGRATION_GUIDE.md) | Branches, dependencies, merge sequence |
| [docs/PROJECT_STATE.md](docs/PROJECT_STATE.md) | What works, what remains, how to run |

---

## Team QuadCore

| Member | Responsibilities |
|--------|------------------|
| Prakash Kumar Sarangi ([@prakash-nitc](https://github.com/prakash-nitc)) | Semantic retrieval, duplicate detection, evidence assessment, SQLite persistence, search and access restrictions, retrieval evaluation |
| Suryashis | Groq LLM client, RAG generation, citation validation, decision policy, FastAPI and orchestration, audit logging, recommendation evaluation, final integration |
| Pranay | Embeddings, ChromaDB indexing, LLM classification, k-NN neighbour vote, classification confidence, priority matrix, classification evaluation |
| Venky | Synthetic dataset and preprocessing, dataset validation, TF-IDF baseline, Streamlit UI, analyst feedback, MTTR analytics, evaluation report |

## Contributing

Every team member commits their own work from their own GitHub account through a branch and a Pull Request. See **[CONTRIBUTING.md](CONTRIBUTING.md)** for the workflow.

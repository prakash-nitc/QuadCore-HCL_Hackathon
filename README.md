# ResolveIQ

**Intelligent IT Ticket Analysis and Resolution Assistant**
Team QuadCore · HCLTech Future Ready AI Engineer Hackathon

> **Status: complete and working end to end.** ResolveIQ is **hosted locally**: the FastAPI backend and the Streamlit UI run on your own machine (`localhost`), and it is not deployed to a public server. Follow [How to run it locally](#how-to-run-it-locally) to start it in a few minutes.

---

## What it does

IT service desks receive large numbers of tickets, and most of them describe problems that were already solved before. Analysts still read, classify and prioritise every ticket by hand, then search old tickets for a fix. That makes resolution slow and inconsistent, and increases **MTTR (Mean Time To Resolve)**.

For each new ticket, ResolveIQ:

1. **Classifies** it (8 categories, 36 subcategories) using an LLM, and sets **priority** from a fixed impact × urgency matrix.
2. **Finds similar resolved tickets** by meaning (semantic search), and flags **potential duplicates** of tickets that are still open.
3. **Recommends fix steps** built **only** from those resolved tickets (RAG), with the source ticket IDs as citations.
4. **Validates every citation** in code, so the AI cannot invent evidence.
5. **Decides openly**: *recommend*, *recommend with caution*, *review alternatives*, *ask for more information* or *escalate*, and shows the reasons.
6. **Records everything**: an audit trail, analyst feedback (useful / incorrect / unresolved) and timestamps for MTTR.

It **recommends and never executes**: the analyst stays in control.

> **Guiding principle:** AI understands language and drafts answers from evidence. Deterministic code decides, calculates, validates and records.

## Functional requirements

| ID | Requirement | How ResolveIQ handles it |
|----|-------------|--------------------------|
| FR-01 | Ticket classification | LLM picks from a fixed taxonomy (validated); priority comes from the impact × urgency matrix |
| FR-02 | Duplicate and similarity detection | MiniLM embeddings + ChromaDB cosine search; open tickets on the same service within 72 h are flagged as duplicates |
| FR-03 | Resolution recommendation | Retrieval-augmented generation that uses only resolved historical tickets |
| FR-04 | Evidence and traceability | Cited ticket IDs are checked in code; root cause and steps are copied from the database |
| FR-05 | Confidence and fallback | High/Medium/Low confidence with reasons; no evidence means escalation, not a guess; works in degraded mode if the LLM is down |
| FR-06 | Analyst feedback | Useful / incorrect / unresolved, stored with the analysis |
| FR-07 | Search and filtering | Semantic search plus filters (category, service, status, environment, dates) |
| FR-08 | Audit-friendly output | One audit record per analysis, with versions, evidence and decisions; restricted data is redacted |
| FR-09 | MTTR measurement | Creation, recommendation and resolution timestamps; MTTR compared with a clearly labelled synthetic baseline |

## Architecture

```mermaid
flowchart LR
    U(["Analyst"]) --> UI["Streamlit UI :8501"]
    UI --> API["FastAPI :8000"]
    API --> P["Preprocess<br/>clean + mask PII"]
    P --> C["Classify<br/>LLM call 1"]
    P --> R["Retrieve similar tickets<br/>MiniLM + ChromaDB"]
    C --> PR["Priority matrix<br/>+ confidence"]
    R --> E["Duplicates + evidence"]
    E --> G["Recommend<br/>LLM call 2, evidence only"]
    G --> V["Validate citations"]
    PR --> D["Decision policy"]
    V --> D
    D --> DB[("SQLite<br/>tickets, audit, feedback")]
    C -.-> L["Groq LLM"]
    G -.-> L
```

| Layer | Technology |
|-------|------------|
| UI | Streamlit |
| API | FastAPI + Pydantic |
| LLM | Groq API, model `openai/gpt-oss-120b` (2 calls per ticket) |
| Embeddings | Sentence-Transformers `all-MiniLM-L6-v2` (local, CPU) |
| Vector store | ChromaDB (cosine similarity) |
| Database | SQLite |
| Testing and evaluation | pytest, scikit-learn (TF-IDF baseline, metrics) |

Orchestration is plain Python: no LangChain, agents or model training. Full design rationale: [SOLUTION_DESIGN.md](SOLUTION_DESIGN.md).

## Results

All results are actual measurements. The data is **synthetic** (1,800 historical tickets from 46 issue families, seed 42), and thresholds were tuned on the dev split only.

| Measure (held-out test split) | Result |
|---|---|
| Right incident found first (Hit@1), n = 100 | **0.99** semantic vs **0.84** keyword (TF-IDF) baseline |
| Mean Reciprocal Rank | 0.99 |
| Duplicate detection precision / recall | 0.94 / 0.80 (16 of 20 found, 1 false alarm) |
| Restricted tickets shown to normal analysts | 0 |
| Unfamiliar tickets given false evidence | 0 of 6 |
| End-to-end latency with the live LLM | about 2 to 8 seconds per ticket |
| Automated tests | 102 passed, 39 skipped, 0 failed |

Details: [reports/EVALUATION_REPORT.md](reports/EVALUATION_REPORT.md). Three live worked examples (input, classification, evidence, recommendation, citations): [reports/WORKED_EXAMPLES.md](reports/WORKED_EXAMPLES.md).

**Honest limits:** classification accuracy was not measured at scale because of Groq free-tier rate limits. The MTTR baseline is simulated, so no MTTR reduction is claimed. Real data would be messier than synthetic data.

---

## How to run it locally

ResolveIQ runs entirely on your machine. You need **Python 3.12 or 3.13**, about 2 GB of disk space for dependencies, and a free **Groq API key** from [console.groq.com](https://console.groq.com).

### 1. Get the code and install dependencies

```powershell
git clone https://github.com/prakash-nitc/QuadCore-HCL_Hackathon.git
cd QuadCore-HCL_Hackathon
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Add your API key

Copy `.env.example` to `.env` (`copy .env.example .env` on Windows, `cp .env.example .env` on macOS/Linux) and set:

```
GROQ_API_KEY=your-groq-key
RESOLVEIQ_SECURITY_ANALYST_KEY=any-secret-you-choose     # optional: lets you view restricted security tickets
```

The key stays on the backend. `.env` is git-ignored and never committed.

### 3. Build the local database and search index (one time)

```powershell
python -m resolveiq.bootstrap
```

This loads the 1,800 tickets from `datasets/` into SQLite and builds the ChromaDB index under `storage/`. It is safe to run again: it does nothing if everything is already built. The first run downloads the MiniLM model (about 90 MB).

### 4. Start the backend (terminal 1)

```powershell
uvicorn resolveiq.api.main:app --port 8000
```

API and Swagger docs: **http://localhost:8000/docs**

### 5. Start the UI (terminal 2, with the virtual environment activated)

```powershell
python -m streamlit run resolveiq/ui/streamlit_app.py
```

UI: **http://localhost:8501**. It connects to `http://localhost:8000` by default; set `RESOLVEIQ_API_URL` to point it elsewhere.

The first analysis after startup can take up to a minute while the embedding model warms up. After that, each ticket takes a few seconds.

### Try these tickets

| Title | Description | Service | Expected |
|---|---|---|---|
| Account locked out after password change | I changed my password this morning and now Windows login says my account is locked. My phone still has the old password saved in the mail app. | Windows Login | RECOMMEND, with cited fix |
| Can't get onto the corporate network from home | Working remotely, the VPN client keeps spinning on connecting and then times out. Internet works fine otherwise. | VPN | RECOMMEND (paraphrase found) |
| Smart whiteboard in boardroom shows purple tint | The interactive whiteboard displays everything with a purple tint and the pen calibration drifts. | Other | ESCALATE, no recommendation |
| Help | System not working | (empty) | REQUEST_INFO |

Then submit feedback, mark the ticket resolved, and open the **MTTR**, **Search** and **Audit** pages.

### Other commands

```powershell
python -m pytest                                              # run the test suite
python -m resolveiq.eval.retrieval_evaluation --split test    # retrieval metrics (no LLM needed)
python -m resolveiq.eval.worked_examples                      # live worked examples (backend must be running)
python -m resolveiq.data.generate_dataset                     # regenerate the synthetic dataset (seed 42)
```

### Optional: containers

`deploy/Dockerfile` (backend, runs the bootstrap and then the API) and `deploy/Dockerfile.ui` (UI) are included as a starting point for hosting. They have **not** been built or tested yet; the local run above is the verified way to run ResolveIQ.

---

## Repository structure

```
.
├── resolveiq/
│   ├── config/        # taxonomy, priority matrix, thresholds
│   ├── core/          # schemas, settings, priority engine, orchestrator
│   ├── database/      # SQLite schema, repository, seeding
│   ├── data/          # issue families, dataset generator, preprocessing, validation
│   ├── ai/            # LLM client, embeddings, classifier, confidence, RAG, citation validator
│   ├── retrieval/     # vector store, index builder, similarity search, duplicates, evidence
│   ├── policy/        # decision policy
│   ├── services/      # search, audit, feedback, MTTR
│   ├── api/           # FastAPI app
│   ├── ui/            # Streamlit app
│   ├── eval/          # evaluation scripts, keyword baseline, worked examples
│   └── bootstrap.py   # one-command local setup
├── datasets/          # synthetic dataset (history, dev, test, special) + dataset card
├── reports/           # evaluation report and worked examples
├── tests/             # pytest suite and fixtures
├── deploy/            # Dockerfiles (untested)
├── SOLUTION_DESIGN.md
└── requirements.txt
```

## Limitations and next steps

- Synthetic data only; the next step is testing on real, anonymised tickets from ServiceNow or Jira.
- Classification and recommendation quality need a larger evaluation (the code is ready; it was limited by API rate limits).
- The embedding model struggles with scope ("only my laptop" vs "the whole office").
- Newly submitted tickets are not yet indexed, so two live submissions can't be detected as duplicates of each other.
- Demo access keys are not real authentication; production would need SSO and role-based access, PostgreSQL, a managed vector database, and monitoring.

## Team QuadCore

| Member | Responsibilities |
|--------|------------------|
| Prakash Kumar Sarangi ([@prakash-nitc](https://github.com/prakash-nitc)) | Semantic retrieval, duplicate detection, evidence assessment, SQLite persistence, search and access control, retrieval evaluation |
| Suryashis | Groq LLM client, RAG recommendations, citation validation, decision policy, FastAPI and orchestration, audit logging |
| Pranay | Embeddings, ChromaDB indexing, LLM classification, neighbour vote, classification confidence, priority matrix |
| Venkatesh | Synthetic dataset and preprocessing, dataset validation, Streamlit UI, feedback, MTTR analytics, TF-IDF baseline |

Implementation was AI-assisted (Claude Code). Each member reviewed, tested and owns their modules. Contribution workflow: [CONTRIBUTING.md](CONTRIBUTING.md).

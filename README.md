# ResolveIQ

**Intelligent IT Ticket Analysis and Resolution Assistant**
Team QuadCore · HCLTech Future Ready AI Engineer Hackathon

> **Status: Design phase.** The solution design is complete and under review. Implementation has not started yet, so this repository has no application code. Setup and run instructions will be added during implementation.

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
| 1 | Problem analysis and solution design ([SOLUTION_DESIGN.md](SOLUTION_DESIGN.md)) | ✅ Draft complete, under review |
| 2 | Design presentation for the evaluation panel | ⏳ Next |
| 3 | Implementation: dataset, pipeline, API, UI | ⏳ Planned |
| 4 | Evaluation report, worked examples, final README | ⏳ Planned |

---

## Repository structure

```
.
├── README.md              # This file
├── SOLUTION_DESIGN.md     # Full solution design and justification
├── CONTRIBUTING.md        # Branching, commit and PR workflow for the team
├── docs/
│   └── TEAM_PLAN.md       # Phase plan and ownership
└── .github/               # PR and issue templates
```

The application layout planned for implementation is described in [SOLUTION_DESIGN.md §5.5](SOLUTION_DESIGN.md#55-proposed-module-layout-description-only-no-files-are-created-in-this-phase).

## Getting started

*To be added in Phase 3, covering environment setup, the Groq API key in `.env`, dataset generation, indexing, and running the API and UI.*

---

## Team QuadCore

| Member | GitHub | Role |
|--------|--------|------|
| Prakash Kumar Sarangi | [@prakash-nitc](https://github.com/prakash-nitc) | TBD |
| Member 2 | `@username` | TBD |
| Member 3 | `@username` | TBD |
| Member 4 | `@username` | TBD |

## Contributing

Every team member commits their own work from their own GitHub account through a branch and a Pull Request. See **[CONTRIBUTING.md](CONTRIBUTING.md)** for the workflow.

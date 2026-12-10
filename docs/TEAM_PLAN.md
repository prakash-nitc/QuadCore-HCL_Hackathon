# Team plan and work division

> Each member owns separate files and tasks, so we don't overlap.

## Ownership

Final file ownership is in **[TEAM_OWNERSHIP.md](TEAM_OWNERSHIP.md)**. The merge order (waves 0–4) is in **[INTEGRATION_GUIDE.md](INTEGRATION_GUIDE.md)**.

| Member | Primary area |
|--------|--------------|
| Prakash | Retrieval, duplicates, evidence, SQLite persistence, search and access restrictions, retrieval evaluation |
| Suryashis | Groq client, RAG generation, citations, decision policy, FastAPI and orchestration, audit, final integration |
| Pranay | Embeddings, ChromaDB index, LLM classification, neighbour vote, confidence, priority matrix |
| Venky | Synthetic dataset, preprocessing, TF-IDF baseline, Streamlit UI, feedback, MTTR, evaluation report |

---

## Phases

Each phase ends with a **merge to `main` that works**. Tick off items as they're done.

### Phase 0: Kickoff (first ~30–60 min, everyone together)
- [ ] Read the problem statement and agree on the solution approach
- [ ] Choose the tech stack
- [ ] Fill in the ownership table above
- [ ] Write the API/data contracts in `docs/CONTRACTS.md`
- [ ] Create the folder skeleton and push it to `main` (one person)
- [ ] Create GitHub Issues for the Phase 1 tasks and assign them

### Phase 1: Foundation / MVP skeleton
| Task | Owner | Issue | Status |
|------|-------|-------|--------|
|      |       |       |        |

### Phase 2: Core features
| Task | Owner | Issue | Status |
|------|-------|-------|--------|
|      |       |       |        |

### Phase 3: Integration and polish
| Task | Owner | Issue | Status |
|------|-------|-------|--------|
|      |       |       |        |

### Phase 4: Testing, demo and submission
- [ ] End-to-end test on a clean clone
- [ ] README setup steps checked
- [ ] Demo script and screenshots/video
- [ ] Presentation / slides
- [ ] Final submission

---

## Sync points
- Quick check-in at the end of each phase: what's done, what's blocked, what's next.
- Merge to `main` at least once per phase. Don't keep everything on your branch until the end.

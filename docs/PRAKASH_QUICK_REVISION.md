# Prakash: quick revision (persistence, retrieval, duplicates, evidence, search)

## 1. What I built
- SQLite repository with access-filtered SQL, plus idempotent seeding (checksum-guarded).
- Semantic top-k retrieval over ChromaDB, with the authoritative re-check against SQLite.
- Separate resolved-only (evidence) and open-only (duplicate) searches.
- Duplicate detection, evidence grouping and sufficiency, search and filtering, retrieval evaluation and calibration, bootstrap.

## 2. Key files and functions
- `database/ticket_repository.py`: `insert_historical_tickets`, `get_ticket_by_id`, `get_tickets_by_ids`, `filter_tickets`, `insert_incoming_ticket`, `get_eval_labels` (evaluation only), `db_connection`
- `database/seed.py`: `seed_database` (sha256 checksum, so a re-run is a no-op and never duplicates rows)
- `retrieval/similarity_search.py`: `retrieve_similar_tickets`, `retrieve_resolved_tickets`, `retrieve_open_tickets`, `build_chroma_where`
- `retrieval/duplicate_detector.py`: `detect_duplicates(ticket, retrieval, now)` (pure function)
- `retrieval/evidence_assessor.py`: `assess_evidence`
- `services/search_service.py`: `search_tickets` (semantic search if a query is given, otherwise SQL browse)
- `eval/retrieval_evaluation.py`; `bootstrap.py`

## 3. Execution flow
1. Embedding text → MiniLM vector → Chroma cosine top-10. The `where` filter carries the access level and status.
2. Similarity = 1 − distance.
3. Fetch full records from SQLite and re-check status and access. Anything missing or restricted is dropped.
4. Ranked `RetrievalResult`.
5. Evidence: keep resolved matches with similarity ≥ 0.575 (evidence floor) → group by `root_cause_code` → similarity-weighted agreement.
   - Strength is Strong when top ≥ 0.65 and there are ≥ 2 matches.
   - Agreement is Consistent or Conflicting.
   - The top 5 go to the LLM.
6. Duplicates are candidates that are Open/In Progress, on the same service, with similarity ≥ 0.525, within 72 h, compatible environment, and a different ID.

## 4. AI concepts
Dense embeddings and cosine similarity; vector database (HNSW); RAG retrieval; similarity is **not** a probability; threshold calibration on a dev split; Hit@K, MRR, precision/recall.

## 5. Design justifications
- **Two status-filtered searches:** in a single mixed top-k, resolved tickets can crowd out open duplicates.
- **No filtering by predicted category:** a wrong classification would otherwise hide the right evidence.
- **SQLite is authoritative:** Chroma metadata can be stale, so access is re-checked on the real record.
- **Restricted looks like not-found:** no existence leak.
- **Thresholds tuned on dev only:** the test split is reported once.

## 6. Likely questions
1. *Why semantic search over keywords?* Paraphrases. On test, semantic Hit@1 is 0.99 vs 0.84 for TF-IDF (n=100).
2. *Why ChromaDB?* Embedded, persistent, cosine, metadata filters, no server. For scale, pgvector or a managed vector DB.
3. *How were thresholds chosen?* Similarity distributions on the dev split: evidence floor 0.575 separates unfamiliar from familiar, duplicate threshold 0.525 gives max F1 on dev.
4. *Duplicate vs similar?* Duplicate = an open ticket, same service, in the time window (link it). Similar = a resolved ticket (reuse its fix).
5. *How are restricted tickets protected?* SQL and Chroma filters plus a re-check; the analyst sees not-found; audit redaction.
6. *Duplicate results?* Test: P 0.941, R 0.80 (16 TP, 1 FP, 4 FN; 20 gold).
7. *Why whole-ticket embeddings, not chunks?* Tickets are short; one vector per ticket keeps citations 1:1.
8. *Why not embed root cause and resolution?* The query side doesn't have them, so they'd skew similarity; they're fetched as evidence instead.
9. *What if the index is missing?* `IndexNotBuilt` is raised and the API reports it. Bootstrap rebuilds when the count doesn't match.
10. *Is the SQL injection-safe?* Every query is parameterised; IN lists are built from placeholders.

## 7. Limitations
- MiniLM is scope-blind ("only me" vs "everyone").
- Some cross-issue duplicate false positives on the same service.
- Live submissions aren't indexed, so they can't be duplicates of each other.
- Synthetic data only.

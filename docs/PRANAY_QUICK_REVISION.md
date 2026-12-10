# Pranay: quick revision (embeddings, index, classification, confidence, priority)

## 1. What I built
- MiniLM embedding service and the persistent ChromaDB index (cosine, safe rebuild, index version).
- LLM classifier validated against the taxonomy.
- Similarity-weighted neighbour vote, rule-based confidence bands, and the deterministic impact×urgency priority engine with overrides.

## 2. Key files and functions
- `ai/embedding_service.py`: `get_model` (loaded once, CPU, local cache first), `embed_text`, `embed_texts` (normalised 384-d vectors)
- `retrieval/vector_store.py`: `create_collection` (`hnsw:space=cosine`), `get_collection`, `ticket_to_metadata`
- `retrieval/index_builder.py`: `build_vector_index` (IDs = ticket IDs, history split only, count validated), `index_status`
- `ai/ticket_classifier.py`: `classify_ticket` (prompt `classify-v1`)
- `ai/neighbour_vote.py`: `calculate_neighbour_vote`, `vote_to_classification`
- `ai/classification_confidence.py`: `calculate_classification_confidence`
- `core/priority_engine.py`: `calculate_priority`
- `eval/classification_evaluation.py`

## 3. Execution flow
1. The LLM receives the taxonomy (definitions) plus the ticket as DATA.
2. It returns JSON: category, subcategory, impact, urgency, rationale, is_ambiguous, missing_information.
3. Pydantic and the taxonomy check validate it. If invalid, there is one repair retry; if still invalid → `LLMOutputInvalid`.
4. In parallel, resolved neighbours ≥ the evidence floor vote by similarity weight.
5. The confidence bands compare the two:
   - Category disagreement or ambiguity → Low.
   - Subcategory disagreement → Medium.
   - Agreement with vote share ≥ 0.6 → High.
   - Neighbour-vote-only → Low.
6. Priority comes from the matrix(impact, urgency), plus the Security and critical-production-outage overrides. Missing impact or urgency → no priority, with a reason.

## 4. AI concepts
Sentence embeddings (MiniLM, 384-d, normalised so cosine = dot product); zero-shot LLM classification with structured output; k-NN voting as an independent check; confidence is **not** a calibrated probability.

## 5. Design justifications
- **LLM, not a trained model:** no real labelled data, 36 classes, short time; the LLM reads free text well.
- **Priority is deterministic:** an auditable business rule, never left to the LLM.
- **Neighbour vote** is a cheap independent signal, and the fallback when Groq fails.
- **Separate confidence bands with reasons** instead of a made-up single number.
- **Same preprocessing at index and query time**, and root cause/resolution excluded from the embeddings.

## 6. Likely questions
1. *Why MiniLM?* Small (about 80 MB), fast on CPU, good semantic quality for short texts.
2. *Why cosine?* Direction-based similarity of normalised embeddings; Chroma is set to cosine explicitly.
3. *How are invalid categories prevented?* Validation against the taxonomy, a repair retry, then an error. Never a free-text category.
4. *How is priority decided?* The ITIL-style impact×urgency matrix in config, plus overrides. It's code, not the LLM.
5. *What does "High confidence" mean?* The LLM and similar resolved tickets agree (vote share ≥ 60%). It's a rule, not a probability.
6. *What if the LLM is down?* The neighbour vote supplies category and subcategory, impact/urgency are None (so no priority), and confidence is Low.
7. *Ambiguous tickets?* `is_ambiguous` gives Low confidence; Insufficient input leads to REQUEST_INFO.
8. *How is evaluation data kept out of the index?* Only the history split is indexed, and the count is checked against SQLite.
9. *Live results?* Account lockout and VPN paraphrase were both classified correctly with High confidence (real Groq).
10. *Classification accuracy?* The evaluation code exists but the larger run wasn't done because of Groq free-tier limits. I won't quote a number.

## 7. Limitations
- No classification accuracy or macro-F1 measured yet.
- Gold impact/urgency are synthetic family defaults.
- The LLM confidence isn't calibrated.

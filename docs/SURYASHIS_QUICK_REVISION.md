# Suryashis: quick revision (LLM client, RAG generation, citations, policy, API, audit)

## 1. What I built
- Groq client: JSON mode, timeouts, 3 attempts with backoff.
- RAG context builder, grounded recommendation generator and extractive fallback.
- Citation validator, deterministic decision policy, orchestrator, audit logging with redaction.
- FastAPI routes plus model warm-up, and the live worked-examples script.

## 2. Key files and functions
- `ai/llm_client.py`: `chat_json`
  - Retries on rate-limit, timeout and 5xx errors.
  - Auth or not-found errors → `LLMUnavailable`; bad JSON → `LLMOutputInvalid`.
  - gpt-oss models run with `reasoning_effort=low`.
- `ai/context_builder.py`: incoming ticket plus one `<evidence ticket_id similarity root_cause_code>` block for each authorised evidence ticket.
- `ai/resolution_generator.py`: `generate_recommendation` (prompt `recommend-v1`), `build_extractive_fallback`
- `ai/evidence_validator.py`: `validate_citations`
- `policy/decision_policy.py`: `decide_action`
- `core/ticket_orchestrator.py`: `analyze_ticket(ticket, access, filters, persist=True)`
- `services/audit_service.py`: `save_analysis`, `get_audit_record`, `redact`
- `api/main.py`, `eval/worked_examples.py`

## 3. Execution flow (`analyze_ticket`)
1. Preprocess (PII mask) → store the incoming ticket.
2. Run **LLM call 1** (classify) in parallel with the resolved-only and open-only retrievals.
3. Neighbour vote → confidence → deterministic priority → duplicates → evidence.
4. If evidence is sufficient and the ticket isn't Insufficient: **LLM call 2** (recommend) → validate citations. If the LLM fails or no path survives, use the extractive fallback.
5. `decide_action` → save the audit record → `AnalysisResult`.

## 4. AI concepts
RAG / grounding; structured JSON output validated by Pydantic; hallucination control by citation checking; prompt injection (ticket text is data); degraded mode; separate confidence signals instead of one blended score.

## 5. Design justifications
- **The LLM only cites IDs.** Code checks each ID against the evidence and copies root cause and steps verbatim from SQLite, so a fabricated citation can't survive.
- **No evidence, no generation.** An unfamiliar ticket gets ESCALATE, not a guess.
- **The policy is deterministic and auditable** (rules 1–6). P1 and Security always get mandatory escalation.
- **It recommends but never executes.** Risk flags mark privileged or destructive steps.
- **Two LLM calls per ticket** keeps cost and latency down; classification runs in parallel with retrieval.

## 6. Likely questions
1. *Why RAG over a chatbot?* Answers come from the organisation's own resolved tickets, with traceable citations.
2. *How do you stop hallucinated citations?* Any ID not in the evidence is removed and recorded in `citation_violations`; a path left with no valid ID is dropped.
3. *What if Groq is down?* Classification falls back to the neighbour vote; the recommendation uses the extractive fallback; `degraded_mode=True`.
4. *Prompt injection?* Ticket text is wrapped as data and the system prompt says to ignore instructions in it. The output must be JSON tied to cited evidence, and the policy can't be changed by the LLM.
5. *Decision rules?* Insufficient input → REQUEST_INFO; no evidence → ESCALATE; no valid path → ESCALATE; Conflicting → REVIEW_ALTERNATIVES; weak signals or extractive → RECOMMEND_WITH_CAUTION; else RECOMMEND.
6. *Why gpt-oss-120b?* llama-3.3-70b was retired on Groq; gpt-oss-120b has JSON mode and runs fast on Groq.
7. *Latency?* 3–8 s per analysis once warm (live worked examples: 5.1–7.6 s end to end).
8. *Audit contents?* Ticket, classification, evidence, recommendation, decision, versions (model, prompts, thresholds, index), latency, linked feedback. Append-only, redacted by role.
9. *Why no LangChain?* Two prompts plus plain Python is easier to read, test and defend.
10. *Root cause confirmed?* Always "Suspected"; the analyst confirms it on resolve.

## 7. Limitations
- Recommendation quality was checked on only 3 live examples; the rubric evaluation is coded but not run (Groq free-tier limits).
- The LLM still guesses a category for vague tickets (the policy still returns REQUEST_INFO).

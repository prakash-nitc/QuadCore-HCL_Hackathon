# ResolveIQ — Evaluation Report (actual results)

Thresholds version `dev-calibrated-1`: evidence floor 0.575 and duplicate threshold 0.525 were chosen on the **dev** split only; the other thresholds are provisional (`calibrated: false`). The test split was not used for tuning. Data is **synthetic** (1,800 history tickets, 46 issue families, seed 42), so these numbers show the pipeline works on held-out wording, not real-world accuracy.

## 1. Retrieval (no LLM, full splits) — `python -m resolveiq.eval.retrieval_evaluation --split test`

| Metric (test split) | Value | n |
|---|---|---|
| Hit@1 / Hit@3 / Hit@5 (gold issue family in top-k) | 0.99 / 0.99 / 0.99 | 100 familiar |
| Precision@5 | 0.97 | 100 |
| TF-IDF keyword baseline Hit@1 / Hit@3 / Hit@5 | 0.84 / 0.94 / 0.96 | 100 |
| MRR@5 | 0.99 | 100 |
| Evidence sufficient for familiar tickets | 0.98 | 100 |
| Dominant root cause = gold root cause | 0.96 | 100 |
| Unfamiliar tickets given "sufficient" evidence (should be 0) | 0.00 | 6 |
| Duplicate detection precision / recall / F1 | 0.941 / 0.80 / 0.865 (TP 16, FP 1, FN 4) | 106 (20 gold duplicates) |
| Restricted tickets returned to a normal analyst | 0 | 106 |

Dev split (used for calibration): Hit@1 0.98, MRR 0.985, duplicate P/R 0.905 / 1.0.
Special split (edge cases): Hit@1 0.938 (n=16), unfamiliar sufficient rate 0 (n=12), 1 duplicate false positive (n=36).

## 2. Live end-to-end (real API + Groq `openai/gpt-oss-120b`) — `python -m resolveiq.eval.worked_examples`

Sample size: **3 tickets** (plus earlier manual live API checks: ambiguous ticket, phishing as analyst and as security analyst). Full details in [WORKED_EXAMPLES.md](WORKED_EXAMPLES.md).

| Scenario | Classification | Priority | Confidence | Evidence | Decision | Citations | End-to-end |
|---|---|---|---|---|---|---|---|
| Known recurring (account lockout) | Access & Authentication / Account Lockout | P3 | High | Strong, Consistent (top 0.791) | RECOMMEND | 5 valid, 0 removed | 6.2 s |
| Paraphrased (VPN from home) | Network & Connectivity / VPN | P3 | High | Strong, Consistent (top 0.797) | RECOMMEND | valid | 5.1 s |
| Unfamiliar (smart whiteboard tint) | Hardware & Devices / Peripherals & Docking | P2 | Low (no neighbours) | None (top 0.268 < floor 0.575) | ESCALATE to End-User Computing, no recommendation | none (nothing generated) | 7.6 s |

Also verified live: feedback (201), analyst-confirmed resolve (200; second resolve → 409), audit record (200, includes feedback), MTTR endpoint, semantic search.

## 3. Not run (honest gaps)

- **Classification accuracy / macro-F1 and recommendation rubric over a larger sample:** code is implemented (`eval/classification_evaluation.py`, `eval/recommendation_evaluation.py`) but was **not run** — Groq free tier is 8k tokens/min and ~3.2k tokens per ticket, and the deadline did not allow a paced 38-ticket run. No numbers are claimed.
- **Recommendation usefulness:** judged only on 3 live examples by inspection; no human rubric scores collected.
- **MTTR:** the baseline (n=1,620, mean 56.47 h) is **synthetic** historical data; assistant-supported MTTR comes from a handful of demo tickets resolved minutes after creation — it is **not** a measured improvement.

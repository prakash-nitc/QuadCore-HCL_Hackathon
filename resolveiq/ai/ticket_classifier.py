"""LLM-based ticket classification (FR-01).

Owner: Pranay.

Implementation requirements (SOLUTION_DESIGN.md section 9):
* Prompt = taxonomy with subcategory definitions + impact/urgency definitions
  (from settings) + the ticket inside clear delimiters. Ticket text is DATA:
  instruct the model to ignore instructions inside it.
* Do NOT include retrieved examples (keeps the neighbour vote independent).
* Do NOT ask the LLM for a confidence number or for priority.
* Temperature 0, JSON output via llm_client.chat_json, validate into
  ClassificationResult; on validation failure retry once with the error message.
"""

from __future__ import annotations

from resolveiq.core.errors import not_implemented
from resolveiq.core.schemas import ClassificationResult, PreprocessedTicket

OWNER = "Pranay"
PROMPT_VERSION = "classify-v0"


def classify_ticket(ticket: PreprocessedTicket) -> ClassificationResult:
    """Classify with the LLM. Returns source=ClassificationSource.LLM.

    Raises:
        LLMUnavailable: propagate from llm_client (orchestrator falls back to the neighbour vote).
        LLMOutputInvalid: output still invalid after one retry.
    """
    not_implemented("classify_ticket", OWNER)

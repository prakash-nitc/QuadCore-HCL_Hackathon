"""Hand-written catalogue of issue families used by the synthetic data generator.

Owner: Venky.

Each family = one real-world problem pattern (SOLUTION_DESIGN.md section 8.4):
category/subcategory (must exist in config/taxonomy.json), services, symptom
phrasings, title/description templates, root cause + root_cause_code,
resolution-step variants, impact/urgency distribution, sensitivity.
Include deliberately confusable families (same symptoms, different cause).
"""

from __future__ import annotations

from resolveiq.core.errors import not_implemented

OWNER = "Venky"


def get_issue_families() -> list[dict]:
    """Return the issue-family catalogue (about 50 families). Structure is owned by Venky."""
    not_implemented("get_issue_families", OWNER)

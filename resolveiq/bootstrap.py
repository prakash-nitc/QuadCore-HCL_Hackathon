"""One-command local/deployment initialisation (idempotent).

Run:  python -m resolveiq.bootstrap
1. Generates the synthetic dataset only if datasets/history.jsonl is missing (seed 42).
2. Seeds SQLite (no-op when the same dataset checksum is already stored).
3. Builds the ChromaDB index only if it is missing or its count differs from SQLite.
"""

from __future__ import annotations

import json

from resolveiq.core.settings import get_settings


def bootstrap() -> dict:
    settings = get_settings()
    report: dict = {}
    if not (settings.dataset_dir / "history.jsonl").exists():
        from resolveiq.data.generate_dataset import main as generate
        generate()
        report["dataset"] = "generated"
    else:
        report["dataset"] = "existing"

    from resolveiq.database.seed import seed_database
    report["database"] = seed_database()

    from resolveiq.database.ticket_repository import count_history_tickets, list_history_tickets
    from resolveiq.retrieval.index_builder import build_vector_index, index_status
    try:
        count = index_status()["count"]
    except Exception:  # IndexNotBuilt or missing storage
        count = -1
    if count != count_history_tickets():
        report["index"] = build_vector_index(list_history_tickets(), rebuild=True).model_dump(mode="json")
    else:
        report["index"] = {"action": "unchanged", "count": count}
    return report


if __name__ == "__main__":
    print(json.dumps(bootstrap(), indent=2, default=str))

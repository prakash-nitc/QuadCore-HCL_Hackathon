"""Load datasets/history.jsonl into SQLite (idempotent).

Owner: Prakash.

* Validates the dataset first (Venkatesh's validator) and refuses to seed an invalid one.
* Stores the sha256 of history.jsonl in schema_meta['dataset_checksum'].
* Re-running with the same file is a no-op; a different file needs --reset, which
  replaces historical tickets + labels in one go (incoming tickets/analyses are kept).

Run: python -m resolveiq.database.seed [--reset] [--dataset-dir datasets]
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from resolveiq.core.errors import DataValidationError
from resolveiq.core.settings import get_settings
from resolveiq.data.dataset_validator import load_all, validate_dataset
from resolveiq.database import ticket_repository as repo

OWNER = "Prakash"


def seed_database(dataset_dir: Path | None = None, reset: bool = False) -> dict:
    """Seed historical tickets. Returns a small report dict. Raises DataValidationError on problems."""
    root = Path(dataset_dir) if dataset_dir else get_settings().dataset_dir
    checksum = hashlib.sha256((root / "history.jsonl").read_bytes()).hexdigest()
    stored_checksum, stored_count = repo.get_meta("dataset_checksum"), repo.count_history_tickets()

    if stored_count and stored_checksum == checksum and not reset:
        return {"action": "unchanged", "tickets": stored_count, "dataset_checksum": checksum}
    if stored_count and not reset:
        raise DataValidationError(
            "the database already holds a different dataset; rerun with --reset to replace it")

    history, examples = load_all(root)
    problems = validate_dataset(history, examples)
    if problems:
        raise DataValidationError(f"dataset invalid ({len(problems)} problems), first: {problems[0]}")

    removed = repo.delete_history_tickets() if stored_count else 0
    inserted = repo.insert_historical_tickets(history)
    actual = repo.count_history_tickets()
    if actual != len(history):
        raise DataValidationError(f"stored {actual} tickets but the dataset has {len(history)}")
    repo.set_meta("dataset_checksum", checksum)
    repo.set_meta("dataset_count", str(actual))
    return {"action": "reset" if removed else "seeded", "removed": removed, "inserted": inserted,
            "tickets": actual, "dataset_checksum": checksum, "db_path": str(get_settings().db_path)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed SQLite with the historical ticket dataset.")
    parser.add_argument("--reset", action="store_true", help="replace existing historical tickets")
    parser.add_argument("--dataset-dir", type=Path, default=None)
    args = parser.parse_args()
    print(json.dumps(seed_database(args.dataset_dir, args.reset), indent=2))


if __name__ == "__main__":
    main()

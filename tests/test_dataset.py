"""Dataset generator, validator and preprocessor (owner: Venkatesh)."""

from __future__ import annotations

import json

import pytest

from resolveiq.core.errors import DataValidationError
from resolveiq.core.schemas import Completeness, Priority, TicketInput
from resolveiq.data.dataset_validator import load_all, load_history, validate_dataset
from resolveiq.data.generate_dataset import generate_dataset
from resolveiq.data.issue_family_catalogue import get_issue_families
from resolveiq.data.ticket_preprocessor import (
    build_embedding_text,
    index_text,
    mask_pii,
    preprocess_ticket,
)
from resolveiq.core.settings import get_settings
from tests.conftest import REAL_DATASET_DIR


@pytest.fixture(scope="module")
def small_dataset(tmp_path_factory):
    out = tmp_path_factory.mktemp("ds")
    generate_dataset(seed=7, n_history=400, output_dir=out)
    return out


# ------------------------------------------------------------------ catalogue
def test_catalogue_covers_full_taxonomy() -> None:
    taxonomy = get_settings().taxonomy
    families = get_issue_families()
    covered = {(f["category"], f["subcategory"]) for f in families}
    expected = {(c.name, s.name) for c in taxonomy.categories for s in c.subcategories}
    assert covered == expected
    assert 40 <= len(families) <= 50
    assert len({f["id"] for f in families}) == len(families)
    assert len({f["root_cause_code"] for f in families}) == len(families)
    for f in families:
        assert len(f["heldout_titles"]) >= 2 and len(f["heldout_descriptions"]) >= 2
        assert not set(f["heldout_descriptions"]) & set(f["descriptions"])


# ------------------------------------------------------------------ generator
def test_generation_is_reproducible(small_dataset, tmp_path) -> None:
    again = generate_dataset(seed=7, n_history=400, output_dir=tmp_path)
    for name in ("history.jsonl", "dev.jsonl", "test.jsonl", "special.jsonl"):
        assert (small_dataset / name).read_bytes() == (again / name).read_bytes()


def test_generated_dataset_is_valid(small_dataset) -> None:
    history, examples = load_all(small_dataset)
    assert len(history) == 400
    problems = validate_dataset(history, examples)
    # a 400-ticket history is below the 1,000 minimum; everything else must pass
    assert problems == ["history has only 400 tickets (need > 1000)"]
    open_tickets = [r for r in history if not r.ticket.is_resolved]
    assert 0.08 <= len(open_tickets) / len(history) <= 0.12
    assert all(t.ticket.root_cause is None and not t.ticket.resolution_steps for t in open_tickets)
    assert any(r.labels.duplicate_of for r in history)
    assert all(not e.ticket.symptoms for e in examples)
    tags = {e.scenario_tag for e in examples}
    assert {"paraphrase", "duplicate", "unfamiliar", "ambiguous", "injection", "restricted", "confusable"} <= tags


def test_validator_detects_leakage_and_bad_labels(small_dataset) -> None:
    history, examples = load_all(small_dataset)
    leaked = examples[0].model_copy(update={"ticket": examples[0].ticket.model_copy(
        update={"description": history[5].ticket.description})})
    bad_priority = history[0].model_copy(update={"ticket": history[0].ticket.model_copy(
        update={"priority": Priority.P1 if history[0].ticket.priority != Priority.P1 else Priority.P4})})
    problems = validate_dataset([bad_priority, *history[1:]], [leaked, *examples[1:]])
    assert any("exact copy of history" in p for p in problems)
    assert any("priority" in p for p in problems)


def test_loader_names_bad_line(tmp_path) -> None:
    path = tmp_path / "history.jsonl"
    path.write_text('{"ticket_id": "INC-100001"}\n', encoding="utf-8")
    with pytest.raises(DataValidationError, match="history.jsonl:1"):
        load_history(path)


def test_committed_dataset_is_valid() -> None:
    if not (REAL_DATASET_DIR / "history.jsonl").exists():
        pytest.skip("datasets/ not generated")
    history, examples = load_all(REAL_DATASET_DIR)
    assert len(history) > 1000
    assert validate_dataset(history, examples) == []
    manifest = json.loads((REAL_DATASET_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["history"] == len(history)


# ------------------------------------------------------------------ preprocessor
def test_pii_masking_keeps_technical_identifiers() -> None:
    text = ("Mail me at jane.doe@example.com or call +91 98765 43210 from 10.20.30.40. "
            "Error ORA-12541, AADSTS50126, 0x80070005, HTTP 503, ticket INC-000123, KB5034441, v2.3.1")
    masked, changed = mask_pii(text)
    assert changed
    assert "jane.doe" not in masked and "98765" not in masked and "10.20.30.40" not in masked
    for token in ("ORA-12541", "AADSTS50126", "0x80070005", "HTTP 503", "INC-000123", "KB5034441", "v2.3.1"):
        assert token in masked


def test_completeness_levels() -> None:
    assert preprocess_ticket(TicketInput(title="Help", description="System not working. Please fix ASAP!!")
                             ).completeness == Completeness.INSUFFICIENT
    partial = TicketInput(title="VPN", description="VPN stuck on connecting since this morning on my laptop.")
    assert preprocess_ticket(partial).completeness == Completeness.PARTIAL
    complete = partial.model_copy(update={"affected_service": "VPN", "symptoms": ["connection timeout"]})
    assert preprocess_ticket(complete).completeness == Completeness.COMPLETE


def test_query_and_index_text_are_symmetric(small_dataset) -> None:
    history, _ = load_all(small_dataset)
    hist = history[0].ticket
    incoming = TicketInput(title=hist.title, description=hist.description, symptoms=hist.symptoms,
                           affected_service=hist.affected_service)
    assert preprocess_ticket(incoming).embedding_text == index_text(hist)
    text = build_embedding_text(hist)
    for leaked in (hist.category, hist.priority.value, hist.root_cause_code or "ZZZ", "FAM-"):
        assert leaked not in text

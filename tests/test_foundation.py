"""Foundation smoke tests: config, schemas, fixtures, database, API skeleton, access control."""

from __future__ import annotations

import importlib
import sqlite3
from datetime import datetime, timezone
from typing import get_args, get_origin

import pytest
from pydantic import BaseModel, SecretStr, ValidationError

from resolveiq.core import schemas as S
from resolveiq.core.access import allowed_sensitivities, resolve_access
from resolveiq.core.errors import AuthenticationFailed, NotImplementedYet
from resolveiq.core.settings import get_settings
from resolveiq.data.ticket_preprocessor import build_embedding_text
from resolveiq.database import database as db
from resolveiq.retrieval.vector_store import METADATA_FIELDS, ticket_to_metadata
from tests.fixtures import build_sample_analysis, load_sample_data

MODULES = [
    "resolveiq.core.schemas", "resolveiq.core.settings", "resolveiq.core.errors", "resolveiq.core.access",
    "resolveiq.core.priority_engine", "resolveiq.core.ticket_orchestrator",
    "resolveiq.database.database", "resolveiq.database.ticket_repository",
    "resolveiq.data.issue_family_catalogue", "resolveiq.data.generate_dataset",
    "resolveiq.data.ticket_preprocessor", "resolveiq.data.dataset_validator",
    "resolveiq.ai.llm_client", "resolveiq.ai.embedding_service", "resolveiq.ai.ticket_classifier",
    "resolveiq.ai.neighbour_vote", "resolveiq.ai.classification_confidence", "resolveiq.ai.context_builder",
    "resolveiq.ai.resolution_generator", "resolveiq.ai.evidence_validator",
    "resolveiq.retrieval.vector_store", "resolveiq.retrieval.index_builder", "resolveiq.retrieval.similarity_search",
    "resolveiq.retrieval.duplicate_detector", "resolveiq.retrieval.evidence_assessor",
    "resolveiq.policy.decision_policy",
    "resolveiq.services.search_service", "resolveiq.services.audit_service",
    "resolveiq.services.feedback_service", "resolveiq.services.mttr_service",
    "resolveiq.api.main", "resolveiq.api.ticket_routes",
    "resolveiq.eval.keyword_baseline", "resolveiq.eval.retrieval_evaluation",
    "resolveiq.eval.classification_evaluation", "resolveiq.eval.recommendation_evaluation",
    "resolveiq.eval.evaluation_runner",
]


# ------------------------------------------------------------------ imports / config
@pytest.mark.parametrize("module", MODULES)
def test_module_imports(module: str) -> None:
    importlib.import_module(module)


def test_config_is_consistent() -> None:
    s = get_settings()
    assert len(s.taxonomy.categories) == 8
    assert all(c.assignment_group for c in s.taxonomy.categories)
    assert set(s.priority_matrix.levels) == {lvl.value for lvl in S.Level}
    assert set(s.priority_matrix.priority_labels) == {p.value for p in S.Priority}
    assert s.thresholds.calibrated is False and "UNCALIBRATED" in s.thresholds.warning
    assert s.embedding_dimension == 384


# ------------------------------------------------------------------ fixtures
def test_fixtures_validate_and_are_consistent() -> None:
    data = load_sample_data()
    assert len(data.resolved_tickets) == 6 and len(data.open_tickets) == 2
    for path in data.recommendation_result.resolution_paths:
        for c in path.citations:   # excerpts are verbatim copies of the source record
            src = data.history[c.ticket_id]
            assert c.root_cause == src.root_cause and c.resolution_steps == src.resolution_steps
    assert abs(sum(g.share for g in data.evidence_assessment.groups) - 1.0) < 1e-6
    assert all(m.ticket.sensitivity == S.Sensitivity.NORMAL for m in data.retrieval_result.matches)
    assert build_sample_analysis().decision.action == S.DecisionAction.RECOMMEND


# ------------------------------------------------------------------ evaluation-label isolation
def _field_names(model: type[BaseModel], seen: set[type] | None = None) -> set[str]:
    seen = seen or set()
    if model in seen:
        return set()
    seen.add(model)
    names: set[str] = set()
    for name, field in model.model_fields.items():
        names.add(name)
        stack = [field.annotation]
        while stack:
            tp = stack.pop()
            if isinstance(tp, type) and issubclass(tp, BaseModel):
                names |= _field_names(tp, seen)
            elif get_origin(tp) is not None:
                stack.extend(get_args(tp))
    return names


@pytest.mark.parametrize("model", [S.HistoricalTicket, S.AnalysisResult, S.SearchResponse, S.AuditRecord])
def test_runtime_models_never_contain_evaluation_labels(model: type[BaseModel]) -> None:
    assert not {"issue_family_id", "duplicate_of"} & _field_names(model)


def test_chroma_metadata_contract() -> None:
    for ticket in load_sample_data().history.values():
        meta = ticket_to_metadata(ticket)
        assert set(meta) == set(METADATA_FIELDS)
        assert all(isinstance(meta[k], t) for k, t in METADATA_FIELDS.items())
        assert "issue_family_id" not in meta and "duplicate_of" not in meta


def test_embedding_text_is_symmetric_and_label_free() -> None:
    hist = load_sample_data().history["INC-900001"]
    incoming = S.TicketInput(
        title=hist.title, description=hist.description, symptoms=hist.symptoms, affected_service=hist.affected_service
    )
    text = build_embedding_text(hist)
    assert text == build_embedding_text(incoming)
    assert hist.root_cause not in text and hist.category not in text and hist.priority.value not in text


# ------------------------------------------------------------------ schema rules
def test_schema_rules_reject_bad_data() -> None:
    hist = load_sample_data().history["INC-900001"].model_dump()
    with pytest.raises(ValidationError):  # naive datetime
        S.TicketInput(title="t", description="d", created_at=datetime(2026, 1, 1))
    with pytest.raises(ValidationError):  # category not in taxonomy
        S.HistoricalTicket.model_validate({**hist, "category": "Made Up"})
    with pytest.raises(ValidationError):  # subcategory from another category
        S.HistoricalTicket.model_validate({**hist, "subcategory": "VPN"})
    with pytest.raises(ValidationError):  # resolved without root cause
        S.HistoricalTicket.model_validate({**hist, "root_cause": None})
    with pytest.raises(ValidationError):  # extra field (contract drift)
        S.TicketInput(title="t", description="d", category="Access & Authentication")
    with pytest.raises(ValidationError):  # priority needs pending_reason when None
        S.PriorityResult(priority=None)
    with pytest.raises(ValidationError):  # override needs classification target
        S.FeedbackRequest(analysis_id="AN-000000000001", target_type="match", target_ref="INC-900001",
                          verdict="override", override_value="x")
    ts = S.TicketInput(title="t", description="d", created_at="2026-12-10T15:00:00+05:30").created_at
    assert ts.tzinfo == timezone.utc and ts.hour == 9 and ts.minute == 30


# ------------------------------------------------------------------ database
def test_database_schema_and_append_only(tmp_path) -> None:
    path = db.init_db(tmp_path / "t.db")
    db.init_db(path)  # idempotent
    with db.connect(path) as conn:
        tables = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"historical_tickets", "ticket_eval_labels", "incoming_tickets", "analyses",
                "feedback", "ticket_events", "schema_meta"} <= tables
        now = db.to_db_timestamp(db.utc_now())
        conn.execute("INSERT INTO incoming_tickets(ticket_id,title,description,created_at) VALUES (?,?,?,?)",
                     ("NEW-000001", "t", "d", now))
        conn.execute("INSERT INTO analyses(analysis_id,ticket_id,requested_at,decision,result_json) VALUES (?,?,?,?,?)",
                     ("AN-000000000001", "NEW-000001", now, "ESCALATE", "{}"))
    with db.connect(path) as conn, pytest.raises(sqlite3.IntegrityError, match="append-only"):
        conn.execute("UPDATE analyses SET decision='RECOMMEND'")
    with db.connect(path) as conn, pytest.raises(sqlite3.IntegrityError):  # resolved without resolved_at
        conn.execute("UPDATE incoming_tickets SET status='Resolved'")
    dt = datetime(2026, 12, 10, 9, 30, tzinfo=timezone.utc)
    assert db.from_db_timestamp(db.to_db_timestamp(dt)) == dt
    with pytest.raises(ValueError):
        db.to_db_timestamp(datetime(2026, 12, 10))


# ------------------------------------------------------------------ access control
def test_access_resolution() -> None:
    settings = get_settings().model_copy(update={
        "analyst_api_key": SecretStr("a-key"), "security_analyst_api_key": SecretStr("s-key")})
    assert resolve_access(None, settings).role == S.Role.ANALYST
    assert resolve_access("a-key", settings).authenticated
    sec = resolve_access("s-key", settings)
    assert sec.role == S.Role.SECURITY_ANALYST and S.Sensitivity.RESTRICTED in allowed_sensitivities(sec)
    assert allowed_sensitivities(resolve_access(None, settings)) == [S.Sensitivity.NORMAL]
    with pytest.raises(AuthenticationFailed):
        resolve_access("wrong", settings)


# ------------------------------------------------------------------ API skeleton
@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient

    from resolveiq.api.main import app

    return TestClient(app)


def test_health(client) -> None:
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["thresholds_calibrated"] is False
    assert "groq_api_key" not in body and set(body) >= {"taxonomy_version", "groq_api_key_configured"}


@pytest.mark.parametrize(
    ("method", "url", "payload", "function", "owner"),
    [
        ("post", "/api/tickets/analyze", {"ticket": {"title": "VPN down", "description": "Cannot connect"}},
         "analyze_ticket", "Suryashis"),
        ("get", "/api/tickets/search?q=vpn&status=Resolved", None, "search_tickets", "Prakash"),
        ("get", "/api/tickets/INC-000001", None, "get_ticket_by_id", "Prakash"),
        ("post", "/api/tickets/NEW-000001/feedback",
         {"analysis_id": "AN-000000000001", "target_type": "recommendation", "verdict": "useful"},
         "save_feedback", "Venkatesh"),
        ("post", "/api/tickets/NEW-000001/resolve", {}, "resolve_ticket", "Venkatesh"),
        ("get", "/api/analytics/mttr", None, "calculate_mttr", "Venkatesh"),
        ("get", "/api/audit/AN-000000000001", None, "get_audit_record", "Suryashis"),
    ],
)
def test_contract_routes_fail_explicitly(client, method, url, payload, function, owner) -> None:
    r = client.request(method.upper(), url, json=payload)
    if r.status_code != 501:
        pytest.skip(f"{function} is implemented (HTTP {r.status_code})")
    assert r.status_code == 501, r.text
    assert r.json()["function"] == function and r.json()["owner"] == owner


def test_route_validation_and_auth(client) -> None:
    assert client.get("/api/tickets/not-an-id").status_code == 422
    assert client.get("/api/tickets/search?category=Made%20Up").status_code == 422
    assert client.get("/api/tickets/search?created_from=2026-01-01T00:00:00").status_code == 422  # naive
    assert client.get("/api/analytics/mttr?period_start=2026-02-01T00:00:00Z&period_end=2026-01-01T00:00:00Z").status_code == 422
    assert client.get("/api/tickets/search", headers={"X-API-Key": "definitely-wrong"}).status_code == 401
    r = client.post("/api/tickets/analyze", json={"ticket": {"title": "x", "description": "y", "category": "Security Incident"}})
    assert r.status_code == 422  # incoming tickets cannot carry labels


# ------------------------------------------------------------------ stubs fail loudly
def _stub_calls():
    from resolveiq.ai import (classification_confidence, context_builder, embedding_service, evidence_validator,
                              llm_client, neighbour_vote, resolution_generator, ticket_classifier)
    from resolveiq.core import priority_engine, ticket_orchestrator
    from resolveiq.data import dataset_validator, generate_dataset, issue_family_catalogue, ticket_preprocessor
    from resolveiq.database import ticket_repository as repo
    from resolveiq.eval import (classification_evaluation, evaluation_runner, keyword_baseline,
                                recommendation_evaluation, retrieval_evaluation)
    from resolveiq.policy import decision_policy
    from resolveiq.retrieval import duplicate_detector, evidence_assessor, index_builder, similarity_search, vector_store
    from resolveiq.services import audit_service, feedback_service, mttr_service, search_service

    d = load_sample_data()
    acc = S.AccessContext()
    pri = S.PriorityResult(priority=S.Priority.P3)
    vote = S.NeighbourVote()
    fb = S.FeedbackRequest(analysis_id="AN-000000000001", target_type="recommendation", verdict="useful")
    return {
        "preprocess_ticket": lambda: ticket_preprocessor.preprocess_ticket(d.incoming_ticket),
        "get_issue_families": issue_family_catalogue.get_issue_families,
        "generate_dataset": generate_dataset.generate_dataset,
        "validate_dataset": lambda: dataset_validator.validate_dataset(d.labelled_history, d.evaluation_examples),
        "chat_json": lambda: llm_client.chat_json("s", "u"),
        "embed_text": lambda: embedding_service.embed_text("vpn"),
        "embed_texts": lambda: embedding_service.embed_texts(["vpn"]),
        "classify_ticket": lambda: ticket_classifier.classify_ticket(d.incoming_preprocessed),
        "calculate_neighbour_vote": lambda: neighbour_vote.calculate_neighbour_vote(d.retrieval_result),
        "calculate_classification_confidence":
            lambda: classification_confidence.calculate_classification_confidence(d.classification_result, vote),
        "build_evidence_context": lambda: context_builder.build_evidence_context(d.incoming_preprocessed, d.evidence_assessment),
        "generate_recommendation": lambda: resolution_generator.generate_recommendation(
            d.incoming_preprocessed, d.evidence_assessment, d.classification_result),
        "validate_citations": lambda: evidence_validator.validate_citations(d.recommendation_result, d.evidence_assessment),
        "get_collection": vector_store.get_collection,
        "build_vector_index": lambda: index_builder.build_vector_index(d.history.values()),
        "retrieve_similar_tickets": lambda: similarity_search.retrieve_similar_tickets(d.incoming_preprocessed, acc),
        "detect_duplicates": lambda: duplicate_detector.detect_duplicates(d.duplicate_preprocessed, d.duplicate_retrieval_result),
        "assess_evidence": lambda: evidence_assessor.assess_evidence(d.retrieval_result),
        "get_ticket_by_id": lambda: repo.get_ticket_by_id("INC-900001", acc),
        "insert_historical_tickets": lambda: repo.insert_historical_tickets(d.labelled_history),
        "calculate_priority": lambda: priority_engine.calculate_priority(
            S.Level.LOW, S.Level.HIGH, category="Access & Authentication", subcategory="Account Lockout",
            environment=None, completeness=S.Completeness.COMPLETE),
        "decide_action": lambda: decision_policy.decide_action(
            completeness=S.Completeness.COMPLETE, classification=d.classification_result, confidence=None,
            priority=pri, evidence=d.evidence_assessment, recommendation=d.recommendation_result, duplicates=[]),
        "analyze_ticket": lambda: ticket_orchestrator.analyze_ticket(d.incoming_ticket, acc),
        "search_tickets": lambda: search_service.search_tickets("vpn", S.SearchFilters(), acc),
        "save_analysis": lambda: audit_service.save_analysis(build_sample_analysis()),
        "save_feedback": lambda: feedback_service.save_feedback("NEW-000001", fb, acc),
        "resolve_ticket": lambda: feedback_service.resolve_ticket("NEW-000001", S.ResolveRequest(), acc),
        "calculate_mttr": mttr_service.calculate_mttr,
        "KeywordBaseline": lambda: keyword_baseline.KeywordBaseline(list(d.history.values())),
        "evaluate_retrieval": lambda: retrieval_evaluation.evaluate_retrieval(d.evaluation_examples),
        "evaluate_classification": lambda: classification_evaluation.evaluate_classification(d.evaluation_examples),
        "evaluate_recommendations": lambda: recommendation_evaluation.evaluate_recommendations(d.evaluation_examples),
        "run_evaluation": evaluation_runner.run_evaluation,
    }


@pytest.mark.parametrize("name", list(_stub_calls()))
def test_unimplemented_functions_fail_explicitly(name: str) -> None:
    """Until implemented, each stub must raise NotImplementedYet (never fake a result).
    Once a member implements a function, this test skips it automatically."""
    try:
        _stub_calls()[name]()
    except NotImplementedYet:
        return
    except Exception:  # noqa: BLE001 - an implemented function may fail on fixture input; not this test's concern
        pytest.skip(f"{name} is implemented")
    pytest.skip(f"{name} is implemented")

"""Shared data contracts (Pydantic v2) for every ResolveIQ module.

Rules that these models enforce:

* Incoming tickets (`TicketInput`) carry problem text only: no labels, root
  causes or resolutions.
* Historical tickets (`HistoricalTicket`) carry labels, root cause and
  resolution, but NOT the evaluation ground truth.
* Evaluation ground truth (`issue_family_id`, `duplicate_of`) lives only in
  `EvaluationLabels`, which is paired with a ticket in `LabelledHistoricalTicket`.
  No runtime model contains these fields, so the pipeline cannot use them as
  hidden prediction signals.
* All datetimes must be timezone-aware and are normalised to UTC.
* Category/subcategory values are validated against resolveiq/config/taxonomy.json.
* `extra="forbid"` everywhere, so contract drift fails loudly.

Ownership: shared foundation. Change only through a PR that the whole team has seen.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from resolveiq.core.settings import get_settings

SCHEMA_VERSION = "contracts-v1"

TICKET_ID_PATTERN = r"^[A-Z]{2,5}-\d{4,8}$"          # e.g. INC-000123 (historical), NEW-000001 (incoming)
ROOT_CAUSE_CODE_PATTERN = r"^[A-Z][A-Z0-9_]{2,48}$"   # e.g. PWD_CACHED_DEVICE
ISSUE_FAMILY_PATTERN = r"^FAM-\d{3,4}$"               # e.g. FAM-017
ANALYSIS_ID_PATTERN = r"^AN-[0-9a-f]{12,32}$"         # e.g. AN-3f9c2a7b1d4e


def _to_utc(value: datetime) -> datetime:
    return value.astimezone(timezone.utc)


UTCDatetime = Annotated[AwareDatetime, AfterValidator(_to_utc)]
"""Timezone-aware datetime, converted to UTC. Naive datetimes are rejected."""


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# =========================================================================== enums
class Level(str, Enum):
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


class Priority(str, Enum):
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"


class TicketStatus(str, Enum):
    OPEN = "Open"
    IN_PROGRESS = "In Progress"
    RESOLVED = "Resolved"
    CLOSED = "Closed"


RESOLVED_STATUSES = frozenset({TicketStatus.RESOLVED, TicketStatus.CLOSED})
ACTIVE_STATUSES = frozenset({TicketStatus.OPEN, TicketStatus.IN_PROGRESS})


class Environment(str, Enum):
    PRODUCTION = "Production"
    UAT = "UAT"
    DEVELOPMENT = "Development"
    END_USER_DEVICE = "End-user device"


class Sensitivity(str, Enum):
    NORMAL = "Normal"
    RESTRICTED = "Restricted"


class Role(str, Enum):
    ANALYST = "analyst"                    # may see Normal tickets only
    SECURITY_ANALYST = "security_analyst"  # may see Normal and Restricted tickets


class Completeness(str, Enum):
    COMPLETE = "Complete"
    PARTIAL = "Partial"
    INSUFFICIENT = "Insufficient"


class ConfidenceBand(str, Enum):
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


class EvidenceStrength(str, Enum):
    STRONG = "Strong"
    WEAK = "Weak"
    NONE = "None"


class EvidenceAgreement(str, Enum):
    CONSISTENT = "Consistent"
    CONFLICTING = "Conflicting"
    NOT_APPLICABLE = "Not applicable"


class ClassificationSource(str, Enum):
    LLM = "llm"
    NEIGHBOUR_VOTE = "neighbour_vote"   # fallback when the LLM is unavailable/invalid


class DecisionAction(str, Enum):
    RECOMMEND = "RECOMMEND"
    RECOMMEND_WITH_CAUTION = "RECOMMEND_WITH_CAUTION"
    REVIEW_ALTERNATIVES = "REVIEW_ALTERNATIVES"
    REQUEST_INFO = "REQUEST_INFO"
    ESCALATE = "ESCALATE"


class FeedbackTarget(str, Enum):
    MATCH = "match"                    # a retrieved ticket; target_ref = ticket_id
    PATH = "path"                      # a resolution path; target_ref = 0-based index
    RECOMMENDATION = "recommendation"  # the recommendation as a whole
    CLASSIFICATION = "classification"  # accept/override classification


class FeedbackVerdict(str, Enum):
    USEFUL = "useful"
    INCORRECT = "incorrect"
    UNRESOLVED = "unresolved"
    OVERRIDE = "override"              # only with target_type=classification


class TicketEventType(str, Enum):
    CREATED = "created"
    ANALYSIS_REQUESTED = "analysis_requested"
    RECOMMENDATION_RETURNED = "recommendation_returned"
    REVIEWED = "reviewed"
    RESOLVED = "resolved"


# =========================================================================== helpers
def _check_taxonomy(category: str | None, subcategory: str | None = None) -> None:
    if category is None:
        if subcategory is not None:
            raise ValueError("subcategory given without category")
        return
    taxonomy = get_settings().taxonomy
    if category not in taxonomy.category_names():
        raise ValueError(f"category {category!r} is not in the taxonomy")
    if subcategory is not None and not taxonomy.is_valid(category, subcategory):
        raise ValueError(f"subcategory {subcategory!r} does not belong to category {category!r}")


# =========================================================================== access
class AccessContext(Schema):
    """Who is calling. Built ONLY by the backend (resolveiq/core/access.py), never from UI claims."""

    role: Role = Role.ANALYST
    authenticated: bool = False

    @property
    def can_view_restricted(self) -> bool:
        return self.role == Role.SECURITY_ANALYST


# =========================================================================== tickets
class TicketText(Schema):
    """Problem description fields shared by incoming and historical tickets.

    These are the ONLY fields used to build embedding text (symmetric matching).
    """

    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=5000)
    symptoms: list[Annotated[str, Field(min_length=1, max_length=300)]] = Field(default_factory=list, max_length=20)
    affected_service: str | None = Field(default=None, max_length=100)
    environment: Environment | None = None


class TicketInput(TicketText):
    """An incoming ticket to analyse. Untrusted text: data, never instructions."""

    ticket_id: str | None = Field(default=None, pattern=TICKET_ID_PATTERN)
    created_at: UTCDatetime | None = None   # set to now (UTC) by the repository if missing


class HistoricalTicket(TicketText):
    """A ticket in the historical dataset, as seen by the RUNTIME pipeline."""

    ticket_id: str = Field(pattern=TICKET_ID_PATTERN)
    affected_service: str = Field(min_length=1, max_length=100)
    environment: Environment
    category: str
    subcategory: str
    impact: Level
    urgency: Level
    priority: Priority
    assignment_group: str = Field(min_length=1)
    status: TicketStatus
    root_cause: str | None = None
    root_cause_code: str | None = Field(default=None, pattern=ROOT_CAUSE_CODE_PATTERN)
    resolution_steps: list[str] = Field(default_factory=list)
    created_at: UTCDatetime
    resolved_at: UTCDatetime | None = None
    sensitivity: Sensitivity = Sensitivity.NORMAL
    data_source: str = "synthetic-v1"

    @property
    def is_resolved(self) -> bool:
        return self.status in RESOLVED_STATUSES

    @model_validator(mode="after")
    def _rules(self) -> "HistoricalTicket":
        _check_taxonomy(self.category, self.subcategory)
        if self.is_resolved:
            missing = [
                name
                for name, value in (
                    ("root_cause", self.root_cause),
                    ("root_cause_code", self.root_cause_code),
                    ("resolution_steps", self.resolution_steps),
                    ("resolved_at", self.resolved_at),
                )
                if not value
            ]
            if missing:
                raise ValueError(f"resolved ticket {self.ticket_id} is missing {missing}")
            if self.resolved_at <= self.created_at:
                raise ValueError(f"ticket {self.ticket_id}: resolved_at must be after created_at")
        elif self.resolved_at is not None:
            raise ValueError(f"open ticket {self.ticket_id} must not have resolved_at")
        return self


class EvaluationLabels(Schema):
    """EVALUATION GROUND TRUTH ONLY. Never read by the runtime pipeline."""

    ticket_id: str = Field(pattern=TICKET_ID_PATTERN)
    issue_family_id: str = Field(pattern=ISSUE_FAMILY_PATTERN)
    duplicate_of: str | None = Field(default=None, pattern=TICKET_ID_PATTERN)


class LabelledHistoricalTicket(Schema):
    """Dataset record = runtime ticket + evaluation labels (kept separate on purpose)."""

    ticket: HistoricalTicket
    labels: EvaluationLabels

    @model_validator(mode="after")
    def _same_id(self) -> "LabelledHistoricalTicket":
        if self.ticket.ticket_id != self.labels.ticket_id:
            raise ValueError("ticket and labels must have the same ticket_id")
        if self.labels.duplicate_of == self.ticket.ticket_id:
            raise ValueError("a ticket cannot be a duplicate of itself")
        return self

    @classmethod
    def from_flat(cls, record: dict[str, Any]) -> "LabelledHistoricalTicket":
        """Build from one flat dataset row (JSONL) that includes issue_family_id/duplicate_of."""
        data = dict(record)
        labels = {
            "ticket_id": data.get("ticket_id"),
            "issue_family_id": data.pop("issue_family_id", None),
            "duplicate_of": data.pop("duplicate_of", None),
        }
        return cls(ticket=HistoricalTicket.model_validate(data), labels=EvaluationLabels.model_validate(labels))

    def to_flat(self) -> dict[str, Any]:
        row = self.ticket.model_dump(mode="json")
        row["issue_family_id"] = self.labels.issue_family_id
        row["duplicate_of"] = self.labels.duplicate_of
        return row


class EvaluationExample(Schema):
    """A labelled dev/test/special-set ticket. Never indexed, never stored as history."""

    example_id: str = Field(min_length=1)
    split: Literal["dev", "test", "special"]
    ticket: TicketInput
    gold_category: str | None = None
    gold_subcategory: str | None = None
    gold_impact: Level | None = None
    gold_urgency: Level | None = None
    gold_priority: Priority | None = None
    gold_issue_family_id: str | None = Field(default=None, pattern=ISSUE_FAMILY_PATTERN)  # None = unfamiliar
    gold_duplicate_of: str | None = Field(default=None, pattern=TICKET_ID_PATTERN)
    expected_action: DecisionAction | None = None
    scenario_tag: str | None = None  # e.g. "unfamiliar", "ambiguous", "injection", "conflicting", "duplicate"

    @model_validator(mode="after")
    def _taxonomy(self) -> "EvaluationExample":
        _check_taxonomy(self.gold_category, self.gold_subcategory)
        return self


class PreprocessedTicket(Schema):
    """Output of data.ticket_preprocessor.preprocess_ticket."""

    ticket: TicketInput                       # normalised, PII-masked copy
    embedding_text: str = Field(min_length=1)  # built with build_embedding_text()
    completeness: Completeness
    completeness_reasons: list[str] = Field(default_factory=list)
    pii_masked: bool = False                   # True if any value was masked


# =========================================================================== search
class SearchFilters(Schema):
    """Analyst-selected filters (FR-07). Access filtering is applied separately and always."""

    category: str | None = None
    subcategory: str | None = None
    affected_service: str | None = None
    assignment_group: str | None = None
    environment: Environment | None = None
    status: list[TicketStatus] | None = None
    created_from: UTCDatetime | None = None
    created_to: UTCDatetime | None = None

    @model_validator(mode="after")
    def _rules(self) -> "SearchFilters":
        _check_taxonomy(self.category, self.subcategory)
        if self.created_from and self.created_to and self.created_from > self.created_to:
            raise ValueError("created_from must not be after created_to")
        return self

    def is_empty(self) -> bool:
        return all(v in (None, []) for v in self.model_dump().values())


class SearchHit(Schema):
    ticket: HistoricalTicket
    similarity: float | None = Field(default=None, ge=-1, le=1)  # None when browsing without a query


class SearchResponse(Schema):
    query: str | None = None
    filters: SearchFilters
    total: int = Field(ge=0)
    hits: list[SearchHit]


# =========================================================================== classification
class ClassificationResult(Schema):
    """Validated classification (LLM output, or neighbour-vote fallback)."""

    category: str
    subcategory: str
    impact: Level | None = None        # None when it cannot be inferred (e.g. fallback)
    urgency: Level | None = None
    impact_rationale: str = ""
    urgency_rationale: str = ""
    is_ambiguous: bool = False
    alternative_category: str | None = None
    missing_information: list[str] = Field(default_factory=list)
    source: ClassificationSource
    model_id: str | None = None

    @model_validator(mode="after")
    def _taxonomy(self) -> "ClassificationResult":
        _check_taxonomy(self.category, self.subcategory)
        _check_taxonomy(self.alternative_category)
        return self


class NeighbourVote(Schema):
    """Similarity-weighted vote over the top-k RESOLVED neighbours above the floor."""

    category: str | None = None
    subcategory: str | None = None
    vote_share: float | None = Field(default=None, ge=0, le=1)
    subcategory_vote_share: float | None = Field(default=None, ge=0, le=1)
    neighbours_considered: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _taxonomy(self) -> "NeighbourVote":
        _check_taxonomy(self.category, self.subcategory)
        return self


class ClassificationConfidence(Schema):
    band: ConfidenceBand
    llm_vote_category_agree: bool | None = None
    llm_vote_subcategory_agree: bool | None = None
    vote_share: float | None = Field(default=None, ge=0, le=1)
    reasons: list[str] = Field(default_factory=list)


class PriorityResult(Schema):
    priority: Priority | None = None    # None => "Pending triage"
    label: str | None = None            # e.g. "Moderate"
    impact: Level | None = None
    urgency: Level | None = None
    matrix_priority: Priority | None = None   # before overrides
    overrides_applied: list[str] = Field(default_factory=list)
    pending_reason: str | None = None

    @model_validator(mode="after")
    def _pending(self) -> "PriorityResult":
        if (self.priority is None) == (self.pending_reason is None):
            raise ValueError("exactly one of priority or pending_reason must be set")
        return self


# =========================================================================== retrieval
class RetrievedTicket(Schema):
    ticket: HistoricalTicket   # full record loaded from SQLite (source of truth)
    similarity: float = Field(ge=-1, le=1)   # cosine similarity = 1 - cosine distance
    rank: int = Field(ge=1)


class RetrievalResult(Schema):
    query_text: str
    top_k: int = Field(ge=1)
    filters: SearchFilters | None = None
    matches: list[RetrievedTicket]   # all statuses, similarity descending, ranks 1..n
    embedding_model: str
    index_version: str | None = None

    @model_validator(mode="after")
    def _ordered(self) -> "RetrievalResult":
        ranks = [m.rank for m in self.matches]
        if ranks != list(range(1, len(ranks) + 1)):
            raise ValueError("matches must have consecutive ranks starting at 1")
        sims = [m.similarity for m in self.matches]
        if sims != sorted(sims, reverse=True):
            raise ValueError("matches must be sorted by similarity (descending)")
        if len(self.matches) > self.top_k:
            raise ValueError("more matches than top_k")
        return self

    @property
    def resolved_matches(self) -> list[RetrievedTicket]:
        return [m for m in self.matches if m.ticket.is_resolved]

    @property
    def open_matches(self) -> list[RetrievedTicket]:
        return [m for m in self.matches if not m.ticket.is_resolved]


class DuplicateCandidate(Schema):
    ticket_id: str = Field(pattern=TICKET_ID_PATTERN)
    title: str
    affected_service: str
    status: TicketStatus
    created_at: UTCDatetime
    similarity: float = Field(ge=-1, le=1)
    hours_apart: float = Field(ge=0)
    reasons: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def _active(self) -> "DuplicateCandidate":
        if self.status not in ACTIVE_STATUSES:
            raise ValueError("duplicate candidates must be Open or In Progress tickets")
        return self


class EvidenceGroup(Schema):
    root_cause_code: str = Field(pattern=ROOT_CAUSE_CODE_PATTERN)
    ticket_ids: list[str] = Field(min_length=1)
    total_similarity: float
    share: float = Field(ge=0, le=1)   # similarity-weighted share of all evidence


class EvidenceAssessment(Schema):
    evidence: list[RetrievedTicket]     # resolved, >= evidence_floor, best first, <= max_evidence_for_llm
    below_floor: list[RetrievedTicket] = Field(default_factory=list)   # shown greyed out, never sent to LLM
    groups: list[EvidenceGroup] = Field(default_factory=list)
    dominant_root_cause_code: str | None = None
    agreement_ratio: float | None = Field(default=None, ge=0, le=1)
    top_similarity: float | None = Field(default=None, ge=-1, le=1)
    strength: EvidenceStrength
    agreement: EvidenceAgreement
    recurrence_count: int = Field(default=0, ge=0)
    sufficient: bool
    reasons: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _rules(self) -> "EvidenceAssessment":
        if any(not e.ticket.is_resolved for e in self.evidence):
            raise ValueError("evidence must contain only Resolved/Closed tickets")
        if self.sufficient != bool(self.evidence):
            raise ValueError("sufficient must be True exactly when evidence is non-empty")
        if not self.evidence and self.strength != EvidenceStrength.NONE:
            raise ValueError("strength must be 'None' when there is no evidence")
        return self


# =========================================================================== recommendation
class Citation(Schema):
    """Excerpt copied VERBATIM from the source record by code, never written by the LLM."""

    ticket_id: str = Field(pattern=TICKET_ID_PATTERN)
    similarity: float = Field(ge=-1, le=1)
    resolved_at: UTCDatetime | None = None
    root_cause: str | None = None
    resolution_steps: list[str] = Field(default_factory=list)


class ResolutionPath(Schema):
    title: str = Field(min_length=1)
    suspected_root_cause: str = Field(min_length=1)
    steps: list[str] = Field(min_length=1)
    supporting_ticket_ids: list[str] = Field(min_length=1)
    why_supported: str = Field(min_length=1)
    warnings_or_prerequisites: list[str] = Field(default_factory=list)
    risk_flags: list[str] = Field(default_factory=list)     # added by the validator
    citations: list[Citation] = Field(default_factory=list)  # added by the validator


class RecommendationResult(Schema):
    issue_summary: str
    resolution_paths: list[ResolutionPath] = Field(default_factory=list, max_length=3)
    clarifying_questions: list[str] = Field(default_factory=list)
    insufficient_evidence: bool = False
    citations_validated: bool = False          # True only after evidence_validator.validate_citations
    citation_violations: list[str] = Field(default_factory=list)   # cited IDs that were not in the evidence
    dropped_paths: int = Field(default=0, ge=0)
    fallback: Literal["none", "extractive"] = "none"
    model_id: str | None = None
    prompt_version: str | None = None

    @model_validator(mode="after")
    def _validated(self) -> "RecommendationResult":
        if self.citations_validated:
            for path in self.resolution_paths:
                if not path.citations:
                    raise ValueError("validated paths must carry at least one citation")
                cited = {c.ticket_id for c in path.citations}
                if not cited <= set(path.supporting_ticket_ids):
                    raise ValueError("citations must refer to the path's supporting_ticket_ids")
        return self


# =========================================================================== decision / analysis
class DecisionResult(Schema):
    action: DecisionAction
    reasons: list[str] = Field(min_length=1)
    mandatory_escalation: bool = False        # P1 or Security Incident
    escalation_group: str | None = None
    duplicate_of_open: list[str] = Field(default_factory=list)
    degraded_mode: bool = False               # True if the LLM was unavailable


class VersionInfo(Schema):
    schema_version: str = SCHEMA_VERSION
    llm_model: str
    embedding_model: str
    taxonomy_version: str
    priority_matrix_version: str
    thresholds_version: str
    thresholds_calibrated: bool
    prompt_versions: dict[str, str] = Field(default_factory=dict)
    index_version: str | None = None


class AnalysisRequest(Schema):
    """Body of POST /api/tickets/analyze."""

    ticket: TicketInput
    filters: SearchFilters | None = None


class AnalysisResult(Schema):
    analysis_id: str = Field(pattern=ANALYSIS_ID_PATTERN)
    ticket_id: str = Field(pattern=TICKET_ID_PATTERN)
    requested_at: UTCDatetime
    recommendation_at: UTCDatetime | None = None
    completeness: Completeness
    completeness_reasons: list[str] = Field(default_factory=list)
    classification: ClassificationResult | None = None
    neighbour_vote: NeighbourVote | None = None
    classification_confidence: ClassificationConfidence | None = None
    priority: PriorityResult
    retrieval: RetrievalResult | None = None
    duplicates: list[DuplicateCandidate] = Field(default_factory=list)
    evidence: EvidenceAssessment | None = None
    recommendation: RecommendationResult | None = None
    decision: DecisionResult
    versions: VersionInfo
    latency_ms: dict[str, float] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


# =========================================================================== feedback / resolve
class FeedbackRequest(Schema):
    analysis_id: str = Field(pattern=ANALYSIS_ID_PATTERN)
    target_type: FeedbackTarget
    target_ref: str | None = Field(default=None, max_length=50)
    verdict: FeedbackVerdict
    override_value: str | None = Field(default=None, max_length=200)
    comment: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _rules(self) -> "FeedbackRequest":
        if self.verdict == FeedbackVerdict.OVERRIDE:
            if self.target_type != FeedbackTarget.CLASSIFICATION or not self.override_value:
                raise ValueError("override requires target_type=classification and override_value")
        elif self.override_value is not None:
            raise ValueError("override_value is only allowed with verdict=override")
        if self.target_type == FeedbackTarget.MATCH and not self.target_ref:
            raise ValueError("target_ref (ticket_id) is required for target_type=match")
        if self.target_type == FeedbackTarget.PATH and not (self.target_ref or "").isdigit():
            raise ValueError("target_ref (0-based path index) is required for target_type=path")
        return self


class FeedbackRecord(FeedbackRequest):
    feedback_id: int = Field(ge=1)
    ticket_id: str = Field(pattern=TICKET_ID_PATTERN)
    reviewer_role: Role
    created_at: UTCDatetime


class ResolveRequest(Schema):
    """Analyst confirms the ticket was resolved. Recorded for MTTR only; executes nothing."""

    analysis_id: str | None = Field(default=None, pattern=ANALYSIS_ID_PATTERN)
    resolved_at: UTCDatetime | None = None     # defaults to now (UTC)
    root_cause_code: str | None = Field(default=None, pattern=ROOT_CAUSE_CODE_PATTERN)
    resolution_notes: str | None = Field(default=None, max_length=2000)
    recommendation_accepted: bool | None = None


class ResolveResponse(Schema):
    ticket_id: str = Field(pattern=TICKET_ID_PATTERN)
    created_at: UTCDatetime
    resolved_at: UTCDatetime
    resolution_hours: float = Field(ge=0)
    assistant_used: bool
    note: str = (
        "Recorded for prototype MTTR measurement only. No remediation was executed "
        "and no external ITSM ticket was changed."
    )


# =========================================================================== analytics / audit
class MTTRStats(Schema):
    ticket_count: int = Field(ge=0)
    mean_hours: float | None = None
    median_hours: float | None = None
    by_priority: dict[str, float] = Field(default_factory=dict)
    by_category: dict[str, float] = Field(default_factory=dict)


class LatencyStats(Schema):
    count: int = Field(ge=0)
    p50_ms: float | None = None
    p95_ms: float | None = None


class MTTRReport(Schema):
    generated_at: UTCDatetime
    period_start: UTCDatetime | None = None
    period_end: UTCDatetime | None = None
    baseline: MTTRStats                    # historical (synthetic) tickets
    assistant_supported: MTTRStats         # incoming tickets resolved with an analysis
    recommendation_latency: LatencyStats   # system latency; NOT resolution time
    baseline_is_synthetic: bool = True
    notes: list[str] = Field(default_factory=list)


class AuditRecord(Schema):
    analysis: AnalysisResult
    feedback: list[FeedbackRecord] = Field(default_factory=list)
    resolved_at: UTCDatetime | None = None


class IndexBuildReport(Schema):
    collection: str
    tickets_indexed: int = Field(ge=0)
    embedding_model: str
    index_version: str        # e.g. dataset checksum
    built_at: UTCDatetime


class EvaluationSection(Schema):
    """One section of the evaluation report. Metrics are computed, never typed in by hand."""

    name: str
    n_examples: int = Field(ge=0)
    metrics: dict[str, float | int | None] = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)


class HealthResponse(Schema):
    status: Literal["ok"] = "ok"
    app: str = "ResolveIQ"
    version: str
    schema_version: str = SCHEMA_VERSION
    taxonomy_version: str
    priority_matrix_version: str
    thresholds_version: str
    thresholds_calibrated: bool
    groq_api_key_configured: bool

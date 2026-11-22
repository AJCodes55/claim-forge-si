"""Versioned shared contracts (PLAN 1D). None = omitted/unknown; Decimal("0") = explicit zero."""

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from .enums import (
    SCHEMA_VERSION,
    CheckStatus,
    ExecutionState,
    InputMode,
    ProvenanceMode,
    ReviewDecision,
    StopReason,
    SupportStatus,
    ToolStatus,
    TriageOutcome,
    WorkflowMode,
)

Id = Annotated[str, Field(pattern=r"^[A-Za-z0-9_\-]{3,64}$")]
EvidenceId = Annotated[str, Field(pattern=r"^ev_[a-z0-9_]{1,60}$")]
ArtifactId = Annotated[str, Field(pattern=r"^art_[a-f0-9]{32}$")]
Sha256 = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
# max_digits bounds magnitude; pydantic rejects NaN/Infinity for Decimal by default.
Money = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
Quantity = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=4)]
UnitPrice = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=4)]
Rate = Annotated[Decimal, Field(ge=0, le=1, max_digits=7, decimal_places=6)]
SchemaVersion = Literal["2.3.0"]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


MaskingClass = Literal["PERSON", "STREET_ADDRESS", "CLAIM_ID", "POLICY_ID", "EMAIL", "PHONE", "LOCATION"]


class EvidenceMaskingMetadata(Contract):
    """Private projection configuration; never a model or shared-export record."""

    version: Literal["evidence-view-v1-synthetic-only", "evidence-view-v2-context-pii", "evidence-view-v3-evaluated-pii"] = "evidence-view-v1-synthetic-only"
    key: str = Field(pattern=r"^[a-f0-9]{64}$", repr=False)
    identifiers: dict[MaskingClass, list[str]] = Field(default_factory=dict, repr=False)

    @model_validator(mode="after")
    def _bounded_identifiers(self):
        values = [value for group in self.identifiers.values() for value in group]
        if len(values) > 100 or any(not value.strip() or not 3 <= len(value) <= 500 for value in values):
            raise ValueError("configured identifiers must be bounded nonblank strings")
        return self


class SharedEvidenceExport(Contract):
    format: Literal["adjudicator-shared-evidence-v1"] = "adjudicator-shared-evidence-v1"
    masking_version: Literal["evidence-view-v1-synthetic-only", "evidence-view-v2-context-pii", "evidence-view-v3-evaluated-pii"] = "evidence-view-v1-synthetic-only"
    extraction_version: str | None = None
    source_packet_hash: Sha256
    policy_id: Id
    policy_version: str
    result: dict[str, Any]
    evidence: list[dict[str, Any]]
    assessments: list[dict[str, Any]]
    decisions: list[dict[str, Any]] = Field(default_factory=list)
    lineage: dict[str, Any] | None = None
    limitations: list[str] = Field(default_factory=list)


class GeoCoordinates(Contract):
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)


class InvoiceLineItem(Contract):
    line_id: str = Field(min_length=1, max_length=32)
    description: str = Field(min_length=1, max_length=500)
    quantity: Quantity
    unit: str | None = Field(default=None, min_length=1, max_length=32)  # None -> unresolved, not rejected
    unit_price: UnitPrice
    stated_amount: Money


class InvoicePayload(Contract):
    currency: Literal["USD"] = "USD"
    line_items: list[InvoiceLineItem] = Field(min_length=1, max_length=100)
    stated_subtotal: Money | None = None
    tax_rate: Rate | None = None  # None = undeclared; 0 = explicitly untaxed
    stated_tax_amount: Money | None = None
    discount_amount: Money | None = None
    discount_timing: Literal["BEFORE_TAX", "AFTER_TAX"] | None = None
    stated_total: Money

    @model_validator(mode="after")
    def _unique_line_ids(self):
        ids = [i.line_id for i in self.line_items]
        if len(ids) != len(set(ids)):
            raise ValueError("invoice line_id values must be unique")
        return self


class ClaimInput(Contract):
    schema_version: SchemaVersion = SCHEMA_VERSION
    case_id: Id
    policy_id: Id
    policy_version: str = Field(min_length=1, max_length=32)
    incident_time: AwareDatetime
    incident_timezone: str = Field(min_length=2, max_length=64)
    location: GeoCoordinates
    narrative: str = Field(min_length=10, max_length=4000)
    input_mode: InputMode
    invoice: InvoicePayload | None = None
    artifact_id: ArtifactId | None = None  # server-generated; clients never send paths

    @model_validator(mode="after")
    def _check(self):
        try:
            tz = ZoneInfo(self.incident_timezone)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError(f"incident_timezone is not a valid IANA timezone: {self.incident_timezone!r}")
        if self.incident_time.utcoffset() != self.incident_time.astimezone(tz).utcoffset():
            raise ValueError("incident_time offset does not match incident_timezone at that instant")
        if self.input_mode == InputMode.STRUCTURED_ENTRY and (self.invoice is None or self.artifact_id):
            raise ValueError("STRUCTURED_ENTRY requires invoice and forbids artifact_id")
        if self.input_mode == InputMode.PDF_UPLOAD and (self.artifact_id is None or self.invoice):
            raise ValueError("PDF_UPLOAD requires artifact_id and forbids a prefilled invoice")
        return self


class PolicyDeclarations(Contract):
    """Synthetic declarations saved at submission; the pinned HO-3 form has no declarations page."""
    schema_version: SchemaVersion = SCHEMA_VERSION
    case_id: Id
    policy_period_start: date | None = None
    policy_period_end: date | None = None
    coverage_a_limit: Money | None = None
    deductible_all_perils: Money | None = None  # None = not declared (C5 unresolved)

    @model_validator(mode="after")
    def _period(self):
        if self.policy_period_start is not None and self.policy_period_end is not None and self.policy_period_end <= self.policy_period_start:
            raise ValueError("policy_period_end must be after policy_period_start")
        return self


class ArtifactReference(Contract):
    schema_version: SchemaVersion = SCHEMA_VERSION
    artifact_id: ArtifactId
    case_id: Id
    sha256: Sha256  # server-computed
    size_bytes: int = Field(ge=1)
    page_count: int = Field(ge=1)
    created_at: AwareDatetime


class PageDiagnostic(Contract):
    page_number: int = Field(ge=1)
    text_chars: int = Field(ge=0)  # non-whitespace characters extracted
    has_images: bool
    low_text: bool  # fallible signal, not a scan verdict


class DraftField(Contract):
    field: str  # "line:<id>", "stated_total", ...
    page_number: int = Field(ge=1)
    line_text: str = Field(max_length=500)  # source span: the extracted line the value came from


class InvoiceDraft(Contract):
    """Unconfirmed extraction. Never authoritative; only a confirmation creates an InvoicePayload."""

    schema_version: SchemaVersion = SCHEMA_VERSION
    case_id: Id
    artifact_id: ArtifactId
    draft_version: int = Field(ge=1)
    extractor_version: str
    invoice: dict[str, Any]  # partial InvoicePayload fields as extracted
    fields: list[DraftField]
    gaps: list[str]
    warnings: list[str]
    pages: list[PageDiagnostic]
    security_signals: list[str] = Field(default_factory=list, max_length=50)


class PDFConfirmationRequest(Contract):
    schema_version: SchemaVersion = SCHEMA_VERSION
    action_id: str = Field(min_length=8, max_length=64)
    case_id: Id
    artifact_id: ArtifactId
    draft_version: int = Field(ge=1)
    expected_case_version: int = Field(ge=1)
    confirmed_invoice: InvoicePayload
    discrepancy_note: str | None = Field(default=None, max_length=1000)


class ToolResult(Contract):
    schema_version: SchemaVersion = SCHEMA_VERSION
    tool_name: str
    attempt_id: str
    status: ToolStatus
    evidence_id: EvidenceId | None = None
    data: dict[str, Any] | None = None  # sanitized
    provenance: dict[str, Any] = Field(default_factory=dict)
    provenance_mode: ProvenanceMode = ProvenanceMode.LIVE
    limitations: list[str] = Field(default_factory=list)
    error: str | None = Field(default=None, max_length=500)
    started_at: AwareDatetime
    completed_at: AwareDatetime
    latency_ms: int = Field(ge=0)

    @model_validator(mode="after")
    def _status_fields(self):
        if self.status == ToolStatus.OK and (self.evidence_id is None or self.data is None):
            raise ValueError("OK tool results require evidence_id and data")
        if self.status != ToolStatus.OK and not self.error:
            raise ValueError("non-OK tool results require an error message")
        return self


class EvidenceEntry(Contract):
    schema_version: SchemaVersion = SCHEMA_VERSION
    evidence_id: EvidenceId
    case_id: Id
    run_id: Id
    kind: Literal["POLICY_EXCERPT", "DERIVED_ARITHMETIC", "WEATHER_CONTEXT", "SECURITY_SIGNAL", "DECLARATIONS", "HUMAN_CLARIFICATION", "PRIOR_REVIEW_FINDINGS"]
    source_ref: str
    query_or_check: str
    status: ToolStatus
    provenance_mode: ProvenanceMode
    limitations: list[str] = Field(default_factory=list)
    payload: dict[str, Any]
    created_at: AwareDatetime


class PolicyChunk(Contract):
    chunk_id: Id
    policy_id: Id
    policy_version: str
    page_number: int = Field(ge=1)
    section: str | None = None
    text: str = Field(min_length=1)


class PolicyCitation(Contract):
    evidence_id: EvidenceId
    policy_id: Id
    policy_version: str
    page_number: int = Field(ge=1)
    section: str | None = None
    chunk_id: Id
    excerpt: str = Field(min_length=10, max_length=1200)
    location_verified: bool = False  # set by trusted code only
    support_status: SupportStatus = SupportStatus.UNKNOWN
    support_method: str | None = None


class PolicyCitationProposal(Contract):
    """The model proposes a quote; application code supplies source identity and verification."""

    evidence_id: EvidenceId
    excerpt: str = Field(min_length=10, max_length=1200)


class SemanticSupportJudgment(Contract):
    support_status: SupportStatus
    rationale: str = Field(min_length=1, max_length=1000)
    missing_conditions: list[str] = Field(default_factory=list, max_length=10)


def placeholder_condition(value: str) -> bool:
    """Exact protocol sentinels only; substantive missing facts are never erased."""
    return value.strip().casefold().rstrip('.;:!') in {
        '', 'none', 'none identified', 'no missing conditions', 'no missing conditions identified',
        'no conditions missing', 'no additional conditions', 'n/a', 'not applicable'}


class SemanticSupportJudgmentV2(SemanticSupportJudgment):
    """Strict current model-reply protocol; legacy judgments remain readable."""
    missing_conditions: list[str] = Field(max_length=10)

    @model_validator(mode="after")
    def _substantive_conditions(self):
        if any(placeholder_condition(value) for value in self.missing_conditions):
            raise ValueError('use an empty list for no missing conditions; list actual missing facts only')
        return self


# EXCLUSION: the facts state an excluded cause (M3 candidate). NO_EXCLUSION: no exclusion is indicated (C4).
FindingCategory = Literal["COVERAGE", "EXCLUSION", "NO_EXCLUSION", "DEDUCTIBLE", "ARITHMETIC", "WEATHER", "INCONSISTENCY", "INFO_GAP"]


class Finding(Contract):
    finding_id: str
    category: FindingCategory
    summary: str = Field(max_length=600)
    evidence_ids: list[EvidenceId] = Field(min_length=1)
    citations: list[PolicyCitation] = Field(default_factory=list)


class ArithmeticCheck(Contract):
    check_id: str  # "line:<id>", "subtotal", "tax", "total"
    expected: Decimal
    stated: Decimal
    difference: Decimal  # stated - expected
    within_tolerance: bool


class ArithmeticResult(Contract):
    status: Literal["CONSISTENT", "MISMATCH", "UNRESOLVED"]
    checks: list[ArithmeticCheck]
    mismatches: list[str]
    unresolved: list[str]
    rounding: str
    tolerance_usd: Decimal
    limitations: list[str]


CheckName = Literal["ARITHMETIC", "WEATHER", "POLICY_COVERAGE", "POLICY_EXCLUSIONS", "POLICY_DEDUCTIBLE", "POLICY_PERIOD"]
PolicyCheckName = Literal["POLICY_COVERAGE", "POLICY_EXCLUSIONS", "POLICY_DEDUCTIBLE", "POLICY_PERIOD"]


class WorkflowDecision(Contract):
    """Trusted bounded follow-up selection; never model-authored tool arguments."""

    case_id: Id
    run_id: Id
    decision_id: Id
    action: Literal["RETRIEVE_POLICY", "REQUEST_CLARIFICATION", "NO_FOLLOWUP"]
    gap: str = Field(min_length=1, max_length=500)
    check_name: CheckName | None
    evidence_ids: list[EvidenceId] = Field(default_factory=list)
    selected_at: AwareDatetime

    @model_validator(mode="after")
    def _allowed_action(self):
        if not self.gap.strip() or len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("decision requires a nonblank summary and distinct evidence references")
        if self.action == "RETRIEVE_POLICY" and (self.check_name is None or not self.check_name.startswith("POLICY_")):
            raise ValueError("policy retrieval requires a trusted policy check")
        if self.action == "REQUEST_CLARIFICATION" and self.check_name is None:
            raise ValueError("clarification requires its affected check")
        if self.action == "NO_FOLLOWUP" and self.check_name is not None:
            raise ValueError("no-follow-up decision cannot select a check")
        return self


class RequiredCheck(Contract):
    name: CheckName
    status: CheckStatus = CheckStatus.PENDING
    evidence_ids: list[EvidenceId] = Field(default_factory=list)
    superseded_attempt_ids: list[str] = Field(default_factory=list)
    note: str | None = None


class PolicyQuestionResult(Contract):
    check_name: PolicyCheckName
    query: str = Field(min_length=1, max_length=500)
    chunk_ids: list[Id] = Field(max_length=2)
    excerpts: list[PolicyChunk] = Field(max_length=2)
    gap: str | None = Field(default=None, min_length=1, max_length=500)

    @model_validator(mode="after")
    def _selection(self):
        if self.chunk_ids != [c.chunk_id for c in self.excerpts] or len(set(self.chunk_ids)) != len(self.chunk_ids):
            raise ValueError("question chunk IDs must match distinct selected excerpts")
        if not self.excerpts and not (self.gap or "").strip():
            raise ValueError("a question with no excerpts must record a retrieval gap")
        return self


class PolicyRetrieval(Contract):
    chunks: list[PolicyChunk] = Field(max_length=12)
    questions: list[PolicyQuestionResult] = Field(max_length=6)


class RequiredCheckRecord(Contract):
    """One immutable check revision; current state is the latest revision in its run."""

    schema_version: SchemaVersion = SCHEMA_VERSION
    case_id: Id
    run_id: Id
    revision: int = Field(ge=1)
    attempt_id: Id | None = None
    check: RequiredCheck
    questions: list[PolicyQuestionResult] = Field(default_factory=list, max_length=3)
    recorded_at: AwareDatetime


class EvidencePacket(Contract):
    """Sealed shared preparation packet; identical across modes for one source case."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: SchemaVersion = SCHEMA_VERSION
    source_case_id: Id
    policy_id: Id
    policy_version: str
    sanitizer_version: str
    claim_view: dict[str, Any]  # model-visible claim facts; no case/policy IDs or exact coordinates
    arithmetic: ArithmeticResult
    policy_chunks: list[PolicyChunk]
    evidence: list[EvidenceEntry]
    tool_attempts: list[ToolResult]
    packet_hash: Sha256 | None = None


class BudgetCounters(Contract):
    replans: int = Field(default=0, ge=0)
    tool_attempts: int = Field(default=0, ge=0)
    model_calls: int = Field(default=0, ge=0)
    tokens_used: int | None = Field(default=None, ge=0)  # None = endpoint did not report
    tokens_reserved: int = Field(default=0, ge=0)
    active_ms: int = Field(default=0, ge=0)


class BudgetReservation(Contract):
    reservation_id: str
    run_id: Id
    kind: Literal["TOOL", "MODEL"]
    tokens_reserved: int = Field(default=0, ge=0)
    status: Literal["RESERVED", "COMMITTED", "INTERRUPTED_UNKNOWN"]
    created_at: AwareDatetime


class FindingSupportAssessment(Contract):
    schema_version: SchemaVersion = SCHEMA_VERSION
    verification_id: Id
    case_id: Id
    run_id: Id
    packet_hash: Sha256
    finding_key: Sha256
    finding: Finding
    source_hash: Sha256 | None = None
    support_status: SupportStatus
    method: Literal["LOCATION_ONLY", "COURSE_MODEL"]
    verifier_version: str = Field(min_length=1, max_length=64)
    rationale: str = Field(min_length=1, max_length=1000)
    validation_errors: list[str] = Field(default_factory=list, max_length=20)
    context_evidence_ids: list[EvidenceId] = Field(default_factory=list, max_length=12)
    fact_evidence_ids: list[EvidenceId] = Field(default_factory=list, max_length=16)
    fact_context_hash: Sha256 | None = None
    limitations: list[str] = Field(default_factory=list)
    counters: BudgetCounters = Field(default_factory=BudgetCounters)
    model_id: str | None = None
    assessed_at: AwareDatetime

    @model_validator(mode="after")
    def _supported(self):
        if self.support_status == SupportStatus.SUPPORTED and (
            self.method != "COURSE_MODEL" or not self.model_id or self.counters.model_calls not in ((1, 2) if self.verifier_version in (
                "policy-support-v9-strict-conditions", "policy-support-v10-clause-specific-no-exclusion"
            ) else (1,))
            or self.counters.tokens_used is None
            or not self.source_hash or self.validation_errors or not self.finding.citations
            or any(not c.location_verified or c.support_status != SupportStatus.SUPPORTED for c in self.finding.citations)
        ):
            raise ValueError("semantic support requires a recorded assessment and nonempty verified citations")
        return self


class InvestigationResult(Contract):
    schema_version: SchemaVersion = SCHEMA_VERSION
    case_id: Id
    run_id: Id
    case_version: int = Field(ge=1)
    workflow_mode: WorkflowMode
    packet_hash: Sha256
    triage_outcome: TriageOutcome  # decided by trusted code
    model_proposed_outcome: TriageOutcome | None = None
    findings: list[Finding]
    unresolved_issues: list[str]
    arithmetic: ArithmeticResult
    weather: dict[str, Any] | None = None
    security_signals: list[str] = Field(default_factory=list)  # never part of the triage label
    validation_errors: list[str] = Field(default_factory=list)
    stop_reason: StopReason
    counters: BudgetCounters
    model_id: str | None = None
    prompt_version: str


class ReviewAction(Contract):
    schema_version: SchemaVersion = SCHEMA_VERSION
    action_id: str = Field(min_length=8, max_length=64)
    case_id: Id
    run_id: Id
    expected_case_version: int = Field(ge=1)
    reviewer_id: str = Field(min_length=2, max_length=64)
    decision: ReviewDecision
    final_outcome: TriageOutcome | None = None
    reason: str | None = Field(default=None, max_length=1000)
    followup_question: str | None = Field(default=None, max_length=500)
    submitted_at: AwareDatetime
    followup_checks: list[CheckName] | None = Field(default=None, max_length=6)

    @model_validator(mode="after")
    def _decision_fields(self):
        if self.followup_checks is not None and len(set(self.followup_checks)) != len(self.followup_checks):
            raise ValueError("follow-up checks must be distinct")
        if self.decision != ReviewDecision.REQUEST_MORE_EVIDENCE and self.followup_checks is not None:
            raise ValueError("only a more-evidence request may select follow-up checks")
        if self.decision == ReviewDecision.OVERRIDE_OUTCOME and (
            self.final_outcome is None or not self.reason or len(self.reason.strip()) < 5
        ):
            raise ValueError("OVERRIDE_OUTCOME requires final_outcome and a reason of at least 5 characters")
        if self.decision == ReviewDecision.REQUEST_MORE_EVIDENCE and not self.followup_question:
            raise ValueError("REQUEST_MORE_EVIDENCE requires followup_question")
        return self


class CaseState(Contract):
    """One run of one source case; benchmark modes get separate run_ids (FR15). run_id None = intake, before any run."""

    schema_version: SchemaVersion = SCHEMA_VERSION
    case_id: Id
    run_id: Id | None = None
    source_case_id: Id
    version: int = Field(ge=1)
    workflow_mode: WorkflowMode | None = None
    execution_state: ExecutionState
    triage_outcome: TriageOutcome | None = None
    input_mode: InputMode
    artifact_id: ArtifactId | None = None
    draft_version: int | None = Field(default=None, ge=1)
    confirmed_invoice_version: int | None = Field(default=None, ge=1)
    plan: list[str] = Field(default_factory=list)
    required_checks: list[RequiredCheck] = Field(default_factory=list)
    evidence_ids: list[EvidenceId] = Field(default_factory=list)
    counters: BudgetCounters = Field(default_factory=BudgetCounters)
    review_history: list[ReviewAction] = Field(default_factory=list)
    stop_reason: StopReason | None = None
    updated_at: AwareDatetime

    @model_validator(mode="after")
    def _state_rules(self):
        investigating = {ExecutionState.INVESTIGATING, ExecutionState.AWAITING_REVIEW, ExecutionState.COMPLETED}
        if self.execution_state in investigating and self.input_mode == InputMode.PDF_UPLOAD and self.confirmed_invoice_version is None:
            raise ValueError("a PDF case cannot investigate before its invoice is confirmed")
        if self.execution_state == ExecutionState.CANCELLED and self.stop_reason != StopReason.USER_CANCELLED:
            raise ValueError("CANCELLED cases must record stop_reason USER_CANCELLED")
        return self


class TraceEvent(Contract):
    schema_version: SchemaVersion = SCHEMA_VERSION
    event_id: str
    case_id: Id
    run_id: Id
    at: AwareDatetime
    step_type: Literal["STATE_TRANSITION", "TOOL_ATTEMPT", "MODEL_CALL", "REVIEW", "STOP"]
    tool_name: str | None = None
    sanitized_args: dict[str, Any] = Field(default_factory=dict)
    status: ToolStatus | None = None
    evidence_ids: list[EvidenceId] = Field(default_factory=list)
    model_id: str | None = None
    prompt_version: str | None = None
    tokens: int | None = None
    latency_ms: int | None = None
    stop_reason: StopReason | None = None
    summary: str | None = Field(default=None, max_length=500)


def utcnow() -> datetime:
    return datetime.now(UTC)


class ExecutionLimits(Contract):
    """Original run limits, restored rather than supplied afresh during recovery."""
    max_replans: int = Field(ge=0, strict=True)
    max_tool_attempts: int = Field(ge=0, strict=True)
    max_active_seconds: float = Field(gt=0, allow_inf_nan=False, strict=True)
    max_tokens: int = Field(ge=0, strict=True)


class DurableBudgetState(Contract):
    version: Literal["durable-budget-v1"] = "durable-budget-v1"
    limits: ExecutionLimits
    counters: BudgetCounters
    pending_outputs: list[Annotated[int, Field(gt=0, strict=True)]] = Field(default_factory=list, max_length=16)
    unknown_usage: bool = False
    stop_reason: StopReason | None = None

    @model_validator(mode="after")
    def _reservation_binding(self):
        if any(type(n) is not int or n <= 0 for n in self.pending_outputs):
            raise ValueError("invalid pending output reservations")
        if sum(self.pending_outputs) > self.counters.tokens_reserved:
            raise ValueError("pending reservations exceed total reserved output")
        if self.unknown_usage and self.counters.tokens_used is not None:
            raise ValueError("unknown usage must remain unknown")
        if self.counters.model_calls and self.counters.tokens_used is None and not self.unknown_usage:
            raise ValueError("unavailable usage cannot be declared known")
        return self


class ExecutionRecord(Contract):
    version: Literal["execution-v1"] = "execution-v1"
    case_id: Id
    run_id: Id
    case_version: int = Field(ge=1)
    invoice_version: int = Field(ge=1)
    packet_hash: Sha256
    owner: str = Field(pattern=r"^[a-f0-9]{32}$", repr=False)
    fence: int = Field(ge=1)
    status: Literal["ACTIVE", "REVIEW", "FAILED", "CANCELLED"]
    heartbeat_at: float = Field(ge=0, allow_inf_nan=False)
    expires_at: float = Field(ge=0, allow_inf_nan=False)
    budget: DurableBudgetState
    validated_result: InvestigationResult | None = None
    source_input_hash: Sha256 | None = None
    trace_version: Literal["trace-event-v1"] | None = None

    @model_validator(mode="after")
    def _execution_bindings(self):
        if self.status == "ACTIVE" and self.expires_at <= self.heartbeat_at:
            raise ValueError("active execution needs a positive lease interval")
        if self.validated_result is not None and (
                self.validated_result.case_id, self.validated_result.run_id, self.validated_result.packet_hash
                ) != (self.case_id, self.run_id, self.packet_hash):
            raise ValueError("validated result is outside this execution")
        return self


class ExecutionCall(Contract):
    version: Literal["execution-call-v1"] = "execution-call-v1"
    case_id: Id
    run_id: Id
    call_id: Id
    fence: int = Field(ge=1)
    kind: Literal["MODEL", "TOOL"]
    operation: Literal["model_completion", "source_tool", "weather", "policy_retrieval", "preparation"]
    status: Literal["PENDING", "COMPLETED", "INTERRUPTED_UNKNOWN"]
    started_at: float = Field(ge=0, allow_inf_nan=False)
    deadline_at: float = Field(ge=0, allow_inf_nan=False)
    reserved_output: int = Field(ge=0)
    request_hash: Sha256 | None = None
    response: dict[str, Any] | None = Field(default=None, repr=False)
    evidence_ids: list[EvidenceId] = Field(default_factory=list, max_length=12)
    tool_attempt_id: Id | None = None
    origin_run_id: Id | None = None
    completed_at: float | None = Field(default=None, ge=0, allow_inf_nan=False)


    @model_validator(mode="after")
    def _call_binding(self):
        if self.kind == "MODEL" and (self.operation != "model_completion" or self.reserved_output <= 0):
            raise ValueError("model call needs a positive output reservation")
        if self.kind == "TOOL" and self.reserved_output != 0:
            raise ValueError("source tool cannot reserve model output")
        if self.deadline_at < self.started_at:
            raise ValueError("call deadline precedes its reservation")
        if (self.status == "PENDING") != (self.completed_at is None):
            raise ValueError("call completion timestamp does not match status")
        return self


class ResumeRequest(Contract):
    action_id: Id
    case_id: Id
    parent_run_id: Id
    review_action_id: str = Field(min_length=8, max_length=64)
    expected_case_version: int = Field(ge=1, strict=True)
    additional_context: str | None = Field(default=None, min_length=1, max_length=2000)

    @model_validator(mode="after")
    def _resume_input(self):
        if self.action_id == self.review_action_id:
            raise ValueError("resume and review action IDs must differ")
        if self.additional_context is not None and not self.additional_context.strip():
            raise ValueError("additional context must be nonblank")
        return self


class ContinuationRecord(Contract):
    version: Literal["human-continuation-v1"] = "human-continuation-v1"
    case_id: Id
    parent_run_id: Id
    child_run_id: Id
    review_action_id: str = Field(min_length=8, max_length=64)
    approved_case_version: int = Field(ge=1)
    invoice_version: int = Field(ge=1)
    packet_hash: Sha256
    review_hash: Sha256
    selected_checks: list[CheckName] = Field(max_length=6)
    approved_budget: DurableBudgetState
    status: Literal["QUEUED", "RUNNING", "DONE", "CANCELLED"]
    resume_action_id: Id | None = None
    resume_hash: Sha256 | None = None

    @model_validator(mode="after")
    def _continuation_binding(self):
        if self.parent_run_id == self.child_run_id or len(set(self.selected_checks)) != len(self.selected_checks):
            raise ValueError("invalid continuation lineage/checks")
        if (self.resume_action_id is None) != (self.resume_hash is None):
            raise ValueError("resume identity must be complete")
        if self.status == "QUEUED" and (self.resume_action_id is not None or self.resume_hash is not None):
            raise ValueError("queued request cannot have a resume identity")
        if self.status in {"RUNNING", "DONE"} and (self.resume_action_id is None or self.resume_hash is None):
            raise ValueError("claimed continuation needs its full resume identity")
        return self


TraceRef = Annotated[str, Field(pattern=r"^[a-z]+_[a-f0-9]{24}$")]


class TraceEvent(Contract):
    version: Literal["trace-event-v1"] = "trace-event-v1"
    sequence: int = Field(ge=1)
    case_ref: TraceRef
    run_ref: TraceRef
    kind: Literal["RUN_STARTED", "PREPARATION_COMPLETED", "CALL_RESERVED", "CALL_DISPATCHED",
        "CALL_COMPLETED", "CALL_UNKNOWN", "CHECKPOINT", "RECOVERED", "REVIEW_READY", "FAILED",
        "CANCELLED", "HUMAN_REVIEW", "CHECK_RECORDED", "CHECK_SNAPSHOT", "DECISION_SELECTED", "SUPPORT_ASSESSED"]
    at: float = Field(ge=0, allow_inf_nan=False)
    workflow_mode: WorkflowMode
    limits: ExecutionLimits | None = None
    counters: BudgetCounters | None = None
    stop_reason: StopReason | None = None
    state_from: ExecutionState | None = None
    state_to: ExecutionState | None = None
    review_decision: ReviewDecision | None = None
    case_version: int | None = Field(default=None, ge=1)
    action_ref: TraceRef | None = None
    parent_run_ref: TraceRef | None = None
    call_ref: TraceRef | None = None
    origin_run_ref: TraceRef | None = None
    attempt_ref: TraceRef | None = None
    evidence_refs: list[TraceRef] = Field(default_factory=list, max_length=128)
    check_name: CheckName | None = None
    check_status: CheckStatus | None = None
    support_status: SupportStatus | None = None
    decision_action: Literal["RETRIEVE_POLICY", "REQUEST_CLARIFICATION", "NO_FOLLOWUP"] | None = None
    operation: Literal["model_completion", "source_tool", "weather", "policy_retrieval", "preparation"] | None = None
    argument_policy: Literal["MASKED_EVIDENCE", "SAVED_WEATHER_LOCATION_TIME", "BOUND_POLICY_CHECK", "LOCAL_PREPARATION"] | None = None
    call_status: Literal["PENDING", "COMPLETED", "INTERRUPTED_UNKNOWN"] | None = None
    dispatch_state: Literal["NOT_STARTED", "BOUND"] | None = None
    reserved_output: int | None = Field(default=None, ge=0)
    tokens_used: int | None = Field(default=None, ge=0, strict=True)
    usage_known: bool | None = None
    duration_ms: int | None = Field(default=None, ge=0)
    inherited_calls: int | None = Field(default=None, ge=0)
    model: Literal["gpt-5-nano", "gpt-5-nano-2025-08-07", "fake", "fake-model", "fake-verifier", "OTHER"] | None = None
    model_ref: TraceRef | None = None
    prompt_version: Literal["baseline-v9-framed-evidence", "policy-support-v8-human-context", "baseline-v10-exact-evidence-ids", "policy-support-v9-strict-conditions", "baseline-v11-exclusion-clause-guide", "policy-support-v10-clause-specific-no-exclusion", "OTHER"] | None = None
    fence: int | None = Field(default=None, ge=1)


class SharedTraceExport(Contract):
    format: Literal["adjudicator-shared-trace-v1"] = "adjudicator-shared-trace-v1"
    case_ref: TraceRef
    run_ref: TraceRef
    workflow_mode: WorkflowMode
    coverage: Literal["NATIVE", "PARTIAL_LEGACY"]
    status: Literal["ACTIVE", "REVIEW", "FAILED", "CANCELLED", "LEGACY"]
    limits: ExecutionLimits | None = None
    counters: BudgetCounters | None = None
    run_local_counters: BudgetCounters | None = None
    unknown_usage: bool | None = None
    pending_output_reservations: list[int] = Field(default_factory=list)
    stop_reason: StopReason | None = None
    parent_run_ref: TraceRef | None = None
    inherited_calls: int = Field(ge=0)
    events: list[TraceEvent] = Field(max_length=4096)
    cost_usd: None = None
    pricing_status: Literal["UNKNOWN"] = "UNKNOWN"
    limitations: list[str]

    @model_validator(mode="after")
    def _native_snapshot(self):
        if self.coverage=="NATIVE" and (
                not self.events or self.events[0].kind!="RUN_STARTED"
                or self.limits is None or self.counters is None or self.status=="LEGACY"
                or self.events[0].limits!=self.limits):
            raise ValueError("native trace needs its original run start, limits and current counters")
        return self

"""API-v1 envelopes and private durable jobs; no HTTP framework dependency here."""
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, StringConstraints, model_validator

from adjudicator.contracts.enums import WorkflowMode, ProvenanceMode
from adjudicator.contracts.schemas import (
    Contract, Id, Sha256, ClaimInput, GeoCoordinates, PolicyDeclarations, ExecutionLimits, ArtifactReference,
)


class AddressLookupRequest(Contract):
    address: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5,
        max_length=160, pattern=r'^[^\x00-\x1f\x7f]+$')]


class AddressMatch(Contract):
    address: str = Field(min_length=1, max_length=160)
    location: GeoCoordinates


class SubmitClaimRequest(Contract):
    claim: ClaimInput
    declarations: PolicyDeclarations | None = None

    @model_validator(mode='after')
    def _scope(self):
        if self.declarations is not None and self.declarations.case_id!=self.claim.case_id:
            raise ValueError('declarations must belong to this claim')
        return self


class StartInvestigationRequest(Contract):
    action_id: Id
    case_id: Id
    expected_case_version: int = Field(ge=1, strict=True)
    workflow_mode: WorkflowMode = WorkflowMode.DYNAMIC_ADAPTIVE_WORKFLOW


class CancelCaseRequest(Contract):
    case_id: Id
    expected_case_version: int = Field(ge=1, strict=True)


class RecoverRunRequest(Contract):
    case_id: Id
    run_id: Id
    expected_case_version: int = Field(ge=1, strict=True)
    action_id: Id


class ApiIssue(Contract):
    location: list[str | int] = Field(max_length=12)
    code: Literal['REQUIRED', 'UNEXPECTED_FIELD', 'INVALID_VALUE']


class ApiError(Contract):
    code: Literal['INVALID_INPUT','UPLOAD_TOO_LARGE','UNSUPPORTED_DOCUMENT','NOT_FOUND','CONFLICT',
        'CONFIRMATION_REQUIRED','RESULT_NOT_READY','QUEUE_FULL','CONFIGURATION','DATABASE_UNAVAILABLE',
        'INTERNAL_ERROR','ORIGIN_REJECTED','HOST_REJECTED','UNSUPPORTED_MEDIA_TYPE','WORKER_UNAVAILABLE',
        'ADDRESS_LOOKUP_UNAVAILABLE']
    message: str
    issues: list[ApiIssue] = Field(default_factory=list,max_length=20)


JobStatus = Literal['QUEUED','RUNNING','SUCCEEDED','FAILED','CONFLICT','CANCELLED','INTERRUPTED']
JobOperation = Literal['INVESTIGATE','RESUME']
JobFailure = Literal['STATE_CONFLICT','CONFIG_CHANGED','WORKER_INTERRUPTED','INTERNAL_ERROR','DATABASE_UNAVAILABLE']


class ApiJobConfig(Contract):
    limits: ExecutionLimits
    weather_mode: ProvenanceMode
    fingerprint: Sha256


class ApiJobRecord(Contract):
    version: Literal['api-job-v1'] = 'api-job-v1'
    job_id: Id
    case_id: Id
    action_id: Id
    run_id: Id
    operation: JobOperation
    status: JobStatus
    owner: str | None = Field(default=None,pattern=r'^[a-f0-9]{32}$',repr=False)
    request_hash: Sha256 = Field(repr=False)
    request_json: str = Field(max_length=10000,repr=False)
    config: ApiJobConfig = Field(repr=False)
    created_at: AwareDatetime
    updated_at: AwareDatetime
    completed_at: AwareDatetime | None = None
    failure_code: JobFailure | None = None

    @model_validator(mode='after')
    def _status(self):
        if self.status=='QUEUED' and self.owner is not None:
            raise ValueError('queued job cannot have a worker')
        if self.status=='RUNNING' and self.owner is None:
            raise ValueError('running job needs its worker identity')
        if (self.status in ('QUEUED','RUNNING')) != (self.completed_at is None):
            raise ValueError('job completion does not match status')
        return self


class ApiJobResponse(Contract):
    workflow_mode: WorkflowMode | None = None
    version: Literal['api-v1'] = 'api-v1'
    job_id: Id
    case_id: Id
    run_id: Id
    operation: JobOperation
    status: JobStatus
    created_at: AwareDatetime
    updated_at: AwareDatetime
    failure_code: JobFailure | None = None
    status_url: str
    case_url: str
    result_url: str


class CaseJobPage(Contract):
    version: Literal['api-v1'] = 'api-v1'
    case_id: Id
    active: ApiJobResponse | None = None
    items: list[ApiJobResponse] = Field(max_length=100)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)
    has_more: bool


class CaseDetail(Contract):
    """Trusted local intake view, never a shareable export or model packet."""
    version: Literal['api-v1'] = 'api-v1'
    state: 'CaseState'
    claim: ClaimInput
    declarations: PolicyDeclarations | None = None
    draft: 'InvoiceDraft | None' = None
    confirmed_invoice: 'InvoicePayload | None' = None
    artifact: ArtifactReference | None = None


from adjudicator.contracts.schemas import (
    CaseState, InvoiceDraft, InvoicePayload, ReviewAction, PDFConfirmationRequest,
)


class ApiReviewRequest(ReviewAction):
    expected_case_version: int = Field(ge=1, strict=True)


class ApiConfirmationRequest(PDFConfirmationRequest):
    expected_case_version: int = Field(ge=1, strict=True)


CaseDetail.model_rebuild()

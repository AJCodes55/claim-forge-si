"""FR14 input state machine: submit -> (PDF) AWAITING_INPUT_CONFIRMATION -> confirm -> VALIDATED.

Confirmed invoices are immutable versions; an amendment adds a new version and returns the case
to AWAITING_INPUT_CONFIRMATION, so runs bound to the old version are stale rather than edited.
"""

import hashlib
import sqlite3
from pathlib import Path

from adjudicator.contracts.enums import ExecutionState, InputMode
from adjudicator.contracts.schemas import (
    PolicyDeclarations,
    ArtifactReference, BudgetCounters, CaseState, ClaimInput, InvoiceDraft, InvoicePayload, PDFConfirmationRequest, utcnow,
)
from adjudicator.ingestion.errors import Conflict, ConfirmationRequired, IntakeError, NotFound
from adjudicator.ingestion.pdf import extract_draft
from adjudicator.storage.db import transaction
from adjudicator.workflows.states import transition

AMENDABLE = {ExecutionState.AWAITING_INPUT_CONFIRMATION, ExecutionState.VALIDATED,
             ExecutionState.AWAITING_REVIEW, ExecutionState.COMPLETED, ExecutionState.FAILED}


def _artifact(conn: sqlite3.Connection, artifact_id: str, case_id: str) -> ArtifactReference:
    row = conn.execute("SELECT artifact_id, case_id, sha256, size_bytes, page_count, created_at FROM artifacts "
                       "WHERE artifact_id = ? AND case_id = ?", (artifact_id, case_id)).fetchone()
    if row is None:
        raise NotFound("artifact not found")
    return ArtifactReference(**dict(zip(("artifact_id", "case_id", "sha256", "size_bytes", "page_count", "created_at"), row)))


def load_case(conn: sqlite3.Connection, case_id: str) -> CaseState:
    row = conn.execute("SELECT state_json FROM cases WHERE case_id = ?", (case_id,)).fetchone()
    if row is None:
        raise NotFound("case not found")
    try:
        return CaseState.model_validate_json(row[0])
    except ValueError:
        raise Conflict("saved case state is incompatible or corrupt; manual recovery required") from None


def load_draft(conn: sqlite3.Connection, case_id: str, draft_version: int) -> InvoiceDraft:
    row = conn.execute("SELECT draft_json FROM invoice_drafts WHERE case_id = ? AND draft_version = ?",
                       (case_id, draft_version)).fetchone()
    if row is None:
        raise NotFound("draft not found")
    return InvoiceDraft.model_validate_json(row[0])


def _save_state(conn: sqlite3.Connection, new: CaseState, expected_version: int) -> CaseState:
    new = CaseState.model_validate(new.model_dump())
    cur = conn.execute("UPDATE cases SET version = ?, state_json = ? WHERE case_id = ? AND version = ?",
                       (new.version, new.model_dump_json(), new.case_id, expected_version))
    if cur.rowcount != 1:
        raise Conflict("stale case version")
    return new


def _add_invoice(conn, case_id: str, invoice: InvoicePayload, source: InputMode, **kw) -> int:
    version = conn.execute("SELECT COALESCE(MAX(invoice_version), 0) + 1 FROM confirmed_invoices WHERE case_id = ?",
                           (case_id,)).fetchone()[0]
    conn.execute("INSERT INTO confirmed_invoices VALUES (?,?,?,?,?,?,?,?,?)",
                 (case_id, version, invoice.model_dump_json(), source.value, kw.get("artifact_id"), kw.get("draft_version"),
                  kw.get("note"), kw.get("action_id"), utcnow().isoformat()))
    return version


def submit_claim(conn: sqlite3.Connection, upload_root: Path, claim: ClaimInput,
                 declarations: PolicyDeclarations | None = None) -> CaseState:
    """Declarations are optional; without them the period/deductible checks stay unresolved."""
    if declarations is not None:
        declarations = PolicyDeclarations.model_validate(declarations.model_dump())
        if declarations.case_id != claim.case_id:
            raise IntakeError("declarations belong to a different case")
    with transaction(conn):
        if conn.execute("SELECT 1 FROM cases WHERE case_id = ?", (claim.case_id,)).fetchone():
            raise Conflict("case already exists")
        common = dict(case_id=claim.case_id, source_case_id=claim.case_id, version=1, input_mode=claim.input_mode, updated_at=utcnow())
        received = CaseState(**common, execution_state=ExecutionState.RECEIVED)
        conn.execute("INSERT INTO cases VALUES (?, 1, ?, ?)",
                     (claim.case_id, claim.model_dump_json(), received.model_dump_json()))
        if claim.input_mode == InputMode.STRUCTURED_ENTRY:
            v = _add_invoice(conn, claim.case_id, claim.invoice, InputMode.STRUCTURED_ENTRY)
            state = transition(received, ExecutionState.VALIDATED, confirmed_invoice_version=v)
        else:
            draft = extract_draft(upload_root, _artifact(conn, claim.artifact_id, claim.case_id), 1)
            conn.execute("INSERT INTO invoice_drafts VALUES (?,?,?,?)", (claim.case_id, 1, claim.artifact_id, draft.model_dump_json()))
            state = transition(received, ExecutionState.AWAITING_INPUT_CONFIRMATION,
                               artifact_id=claim.artifact_id, draft_version=1)
        conn.execute("UPDATE cases SET state_json = ? WHERE case_id = ?", (state.model_dump_json(), claim.case_id))
        if declarations is not None:
            conn.execute("INSERT INTO declarations VALUES (?, ?)", (claim.case_id, declarations.model_dump_json()))
    return state


def load_declarations(conn: sqlite3.Connection, case_id: str) -> PolicyDeclarations | None:
    row = conn.execute("SELECT declarations_json FROM declarations WHERE case_id = ?", (case_id,)).fetchone()
    return PolicyDeclarations.model_validate_json(row[0]) if row else None


def redraft(conn: sqlite3.Connection, upload_root: Path, case_id: str, artifact_id: str, expected_case_version: int) -> CaseState:
    """Invoice amendment from a new upload for a PDF case."""
    with transaction(conn):
        case = load_case(conn, case_id)
        if case.input_mode != InputMode.PDF_UPLOAD:
            raise Conflict("structured-entry cases cannot switch to PDF input")
        if case.execution_state not in AMENDABLE:
            raise Conflict(f"invoice cannot be amended while {case.execution_state}")
        if case.version != expected_case_version:
            raise Conflict("stale case version")
        draft_version = (case.draft_version or 0) + 1
        draft = extract_draft(upload_root, _artifact(conn, artifact_id, case_id), draft_version)
        conn.execute("INSERT INTO invoice_drafts VALUES (?,?,?,?)", (case_id, draft_version, artifact_id, draft.model_dump_json()))
        # A new invoice invalidates the active run snapshot; historical evidence/reviews remain stored.
        return _save_state(conn, transition(case, ExecutionState.AWAITING_INPUT_CONFIRMATION,
            version=case.version + 1, artifact_id=artifact_id, draft_version=draft_version, updated_at=utcnow(),
            confirmed_invoice_version=None, run_id=None, workflow_mode=None, triage_outcome=None,
            plan=[], required_checks=[], evidence_ids=[], counters=BudgetCounters(), stop_reason=None), case.version)


def amend_structured_invoice(conn: sqlite3.Connection, case_id: str, invoice: InvoicePayload, expected_case_version: int) -> CaseState:
    """Invoice amendment for a structured-entry case: a new confirmed version, never an in-place edit."""
    with transaction(conn):
        case = load_case(conn, case_id)
        if case.input_mode != InputMode.STRUCTURED_ENTRY:
            raise Conflict("PDF cases are amended by uploading a new invoice (redraft)")
        if case.execution_state not in AMENDABLE:
            raise Conflict(f"invoice cannot be amended while {case.execution_state}")
        if case.version != expected_case_version:
            raise Conflict("stale case version")
        v = _add_invoice(conn, case_id, invoice, InputMode.STRUCTURED_ENTRY)
        return _save_state(conn, transition(case, ExecutionState.VALIDATED,
            version=case.version + 1, confirmed_invoice_version=v, updated_at=utcnow(),
            run_id=None, workflow_mode=None, triage_outcome=None, plan=[], required_checks=[],
            evidence_ids=[], counters=BudgetCounters(), stop_reason=None), case.version)


def confirm_invoice(conn: sqlite3.Connection, req: PDFConfirmationRequest) -> CaseState:
    """Version-checked, idempotent confirmation; identical replay returns the recorded response."""
    request_hash = hashlib.sha256(req.model_dump_json().encode()).hexdigest()
    with transaction(conn):
        prior = conn.execute("SELECT request_hash, response_json FROM actions WHERE case_id = ? AND action_id = ?",
                             (req.case_id, req.action_id)).fetchone()
        if prior:
            if prior[0] != request_hash:
                raise Conflict("action_id was already used with a different request")
            return CaseState.model_validate_json(prior[1])
        case = load_case(conn, req.case_id)
        if case.execution_state != ExecutionState.AWAITING_INPUT_CONFIRMATION:
            raise Conflict(f"case is {case.execution_state}, not awaiting confirmation")
        if case.version != req.expected_case_version:
            raise Conflict("stale case version")
        if (case.artifact_id, case.draft_version) != (req.artifact_id, req.draft_version):
            raise Conflict("this is not the current draft for the case")
        draft = load_draft(conn, req.case_id, req.draft_version)
        if _differs(draft, req.confirmed_invoice) and not (req.discrepancy_note or "").strip():
            raise IntakeError("discrepancy_note is required when the extraction had gaps or values were edited")
        v = _add_invoice(conn, req.case_id, req.confirmed_invoice, InputMode.PDF_UPLOAD, artifact_id=req.artifact_id,
                         draft_version=req.draft_version, note=req.discrepancy_note, action_id=req.action_id)
        new = _save_state(conn, transition(case, ExecutionState.VALIDATED,
            version=case.version + 1, confirmed_invoice_version=v, updated_at=utcnow()), case.version)
        conn.execute("INSERT INTO actions VALUES (?,?,?,?)", (req.case_id, req.action_id, request_hash, new.model_dump_json()))
    return new


def _differs(draft: InvoiceDraft, confirmed: InvoicePayload) -> bool:
    if draft.gaps:
        return True
    try:
        return InvoicePayload.model_validate(draft.invoice) != confirmed
    except ValueError:
        return True


def investigation_inputs(conn: sqlite3.Connection, case_id: str) -> tuple[ClaimInput, InvoicePayload, int]:
    """The only path from intake to investigation; refuses unconfirmed drafts (typed conflict)."""
    case = load_case(conn, case_id)
    if case.execution_state != ExecutionState.VALIDATED or case.confirmed_invoice_version is None:
        raise ConfirmationRequired(f"case is {case.execution_state}; a confirmed invoice is required before investigation")
    claim_json, invoice_json = conn.execute(
        "SELECT c.claim_json, i.invoice_json FROM cases c JOIN confirmed_invoices i ON i.case_id = c.case_id "
        "WHERE c.case_id = ? AND i.invoice_version = ?", (case_id, case.confirmed_invoice_version)).fetchone()
    return ClaimInput.model_validate_json(claim_json), InvoicePayload.model_validate_json(invoice_json), case.confirmed_invoice_version

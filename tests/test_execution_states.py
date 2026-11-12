"""Explicit lifecycle rules preserve invoice confirmation and separate triage from execution."""
import io
from pathlib import Path

import pytest

from adjudicator.contracts.enums import ExecutionState, InputMode, StopReason, TriageOutcome, WorkflowMode
from adjudicator.contracts.schemas import BudgetCounters, CaseState, ClaimInput, PDFConfirmationRequest, RequiredCheck, ReviewAction, utcnow
from adjudicator.ingestion.intake import (
    amend_structured_invoice, confirm_invoice, load_case, load_draft, redraft, submit_claim,
)
from adjudicator.ingestion.pdf import store_upload
from pdf_factory import INVOICE_LINES, make_pdf
from adjudicator.storage.db import connect
from adjudicator.workflows.states import transition


def case(state=ExecutionState.VALIDATED, **updates):
    return CaseState(case_id="case-state", source_case_id="case-state", version=1,
        execution_state=state, input_mode=InputMode.STRUCTURED_ENTRY,
        confirmed_invoice_version=1, updated_at=utcnow(), **updates)


@pytest.mark.parametrize("source,target", [
    ("RECEIVED", "VALIDATED"), ("RECEIVED", "AWAITING_INPUT_CONFIRMATION"),
    ("AWAITING_INPUT_CONFIRMATION", "VALIDATED"), ("AWAITING_INPUT_CONFIRMATION", "AWAITING_INPUT_CONFIRMATION"),
    ("VALIDATED", "VALIDATED"), ("VALIDATED", "INVESTIGATING"),
    ("INVESTIGATING", "AWAITING_REVIEW"), ("INVESTIGATING", "FAILED"),
    ("AWAITING_REVIEW", "COMPLETED"), ("AWAITING_REVIEW", "INVESTIGATING"),
    ("COMPLETED", "VALIDATED"), ("FAILED", "AWAITING_INPUT_CONFIRMATION"),
])
def test_allowed_transitions_return_new_validated_state(source, target):
    original = case(ExecutionState(source), run_id="run-state", workflow_mode=WorkflowMode.ONE_PASS_BASELINE)
    before = original.model_dump_json()
    changed = transition(original, ExecutionState(target), version=2)
    assert changed.execution_state == target and changed.version == 2
    assert changed is not original and original.model_dump_json() == before


@pytest.mark.parametrize("source,target", [
    ("RECEIVED", "INVESTIGATING"), ("RECEIVED", "COMPLETED"),
    ("AWAITING_INPUT_CONFIRMATION", "INVESTIGATING"), ("VALIDATED", "COMPLETED"),
    ("INVESTIGATING", "COMPLETED"), ("COMPLETED", "INVESTIGATING"),
    ("FAILED", "INVESTIGATING"), ("CANCELLED", "VALIDATED"), ("CANCELLED", "CANCELLED"),
])
def test_forbidden_transitions_are_rejected(source, target):
    original = case(ExecutionState(source), stop_reason=StopReason.USER_CANCELLED if source == "CANCELLED" else None)
    with pytest.raises(ValueError, match="transition"):
        transition(original, ExecutionState(target))


def test_transition_requires_confirmed_invoice_and_run_identity():
    original = case()
    with pytest.raises(ValueError, match="run"):
        transition(original, ExecutionState.INVESTIGATING)
    unconfirmed = original.model_copy(update={"confirmed_invoice_version": None})
    with pytest.raises(ValueError, match="confirmed invoice"):
        transition(unconfirmed, ExecutionState.INVESTIGATING, run_id="run-state", workflow_mode=WorkflowMode.ONE_PASS_BASELINE)
    with pytest.raises(ValueError):
        transition(original, ExecutionState.INVESTIGATING, execution_state=ExecutionState.COMPLETED)


def test_cancellation_requires_explicit_stop_reason_and_does_not_choose_triage():
    original = case()
    with pytest.raises(ValueError, match="USER_CANCELLED"):
        transition(original, ExecutionState.CANCELLED)
    cancelled = transition(original, ExecutionState.CANCELLED, stop_reason=StopReason.USER_CANCELLED)
    assert cancelled.triage_outcome is None and cancelled.version == original.version


def test_amendment_clears_obsolete_run_snapshot_and_preserves_old_invoice(tmp_path):
    claim = ClaimInput.model_validate_json((Path(__file__).parent / "fixtures/contracts/ClaimInput__structured_ready.json").read_text())
    conn = connect(tmp_path / "cases.sqlite3")
    original = submit_claim(conn, tmp_path / "uploads", claim)
    review = ReviewAction(action_id="review-old", case_id=original.case_id, run_id="run-old",
        expected_case_version=1, reviewer_id="reviewer", decision="ACCEPT_RECOMMENDATION", submitted_at=utcnow())
    stale = original.model_copy(update={"execution_state": ExecutionState.AWAITING_REVIEW, "review_history": [review],
        "run_id": "run-old", "workflow_mode": WorkflowMode.ONE_PASS_BASELINE,
        "triage_outcome": TriageOutcome.NEEDS_INFORMATION, "evidence_ids": ["ev_arith"],
        "plan": ["old plan"], "required_checks": [RequiredCheck(name="ARITHMETIC")],
        "counters": BudgetCounters(model_calls=1), "stop_reason": StopReason.CHECKS_COMPLETED})
    conn.execute("UPDATE cases SET state_json=? WHERE case_id=?", (stale.model_dump_json(), stale.case_id))
    amended = amend_structured_invoice(conn, claim.case_id, claim.invoice, stale.version)
    assert amended.execution_state == ExecutionState.VALIDATED and amended.confirmed_invoice_version == 2
    assert amended.run_id is None and amended.workflow_mode is None and amended.triage_outcome is None
    assert amended.plan == amended.required_checks == amended.evidence_ids == []
    assert amended.counters == BudgetCounters() and amended.stop_reason is None
    assert amended.review_history == [review]
    assert load_case(conn, claim.case_id) == amended
    assert conn.execute("SELECT COUNT(*) FROM confirmed_invoices").fetchone()[0] == 2
    conn.close()


def test_pdf_redraft_clears_old_confirmation_and_active_run(tmp_path):
    conn = connect(tmp_path / "cases.sqlite3")
    root = tmp_path / "uploads"
    claim_data = (Path(__file__).parent / "fixtures/contracts/ClaimInput__pdf_upload.json").read_text()
    claim = ClaimInput.model_validate_json(claim_data)
    ref = store_upload(conn, root, claim.case_id, io.BytesIO(make_pdf([(INVOICE_LINES, False)])), 1024 * 1024)
    claim = claim.model_copy(update={"artifact_id": ref.artifact_id})
    submitted = submit_claim(conn, root, claim)
    draft = load_draft(conn, claim.case_id, 1)
    validated = confirm_invoice(conn, PDFConfirmationRequest(action_id="confirm-0001", case_id=claim.case_id,
        expected_case_version=submitted.version, artifact_id=ref.artifact_id, draft_version=1,
        confirmed_invoice=draft.invoice))
    stale = validated.model_copy(update={"execution_state": ExecutionState.COMPLETED,
        "run_id": "run-old", "workflow_mode": WorkflowMode.ONE_PASS_BASELINE,
        "triage_outcome": TriageOutcome.NEEDS_INFORMATION})
    conn.execute("UPDATE cases SET state_json=? WHERE case_id=?", (stale.model_dump_json(), stale.case_id))
    amended = redraft(conn, root, claim.case_id, ref.artifact_id, stale.version)
    assert amended.execution_state == ExecutionState.AWAITING_INPUT_CONFIRMATION
    assert amended.confirmed_invoice_version is None and amended.run_id is None and amended.triage_outcome is None
    assert amended.draft_version == 2
    assert conn.execute("SELECT COUNT(*) FROM confirmed_invoices").fetchone()[0] == 1
    conn.close()

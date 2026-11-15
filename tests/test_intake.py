import hashlib
import io
import json
import os
from pathlib import Path

import pytest
from pdf_factory import INVOICE_LINES, make_pdf
from pypdf import PdfWriter

from adjudicator.contracts.enums import ExecutionState
from adjudicator.contracts.schemas import ClaimInput, InvoicePayload, PDFConfirmationRequest
from adjudicator.ingestion.errors import Conflict, ConfirmationRequired, IntakeError, NotFound, UnsupportedDocument, UploadTooLarge
from adjudicator.ingestion.intake import (
    amend_structured_invoice, confirm_invoice, investigation_inputs, load_case, load_draft, redraft, submit_claim,
)
from adjudicator.ingestion.pdf import artifact_path, store_upload
from adjudicator.storage.db import connect
from adjudicator.workflows.baseline import build_packet

FIX = Path(__file__).parent / "fixtures" / "contracts"
MiB = 1024 * 1024


@pytest.fixture
def env(tmp_path):
    return connect(tmp_path / "db.sqlite3"), tmp_path / "uploads"


def upload(env, data: bytes, case_id="CASE-DEV-004", limit=10 * MiB):
    conn, root = env
    return store_upload(conn, root, case_id, io.BytesIO(data), limit)


def pdf_claim(artifact_id: str, case_id="CASE-DEV-004") -> ClaimInput:
    data = json.loads((FIX / "ClaimInput__pdf_upload.json").read_text())
    return ClaimInput.model_validate({**data, "case_id": case_id, "artifact_id": artifact_id})


def confirm_req(state, invoice: dict, action_id="act-confirm-0001", note=None):
    return PDFConfirmationRequest(action_id=action_id, case_id=state.case_id, artifact_id=state.artifact_id,
                                  draft_version=state.draft_version, expected_case_version=state.version,
                                  confirmed_invoice=invoice, discrepancy_note=note)


def leftover_files(env):
    return sorted(p.name for p in env[1].iterdir()) if env[1].exists() else []


# --- upload boundary -------------------------------------------------------

def test_upload_stores_private_file_with_server_hash(env):
    data = make_pdf([(INVOICE_LINES, False)])
    ref = upload(env, data)
    path = artifact_path(env[1], ref.artifact_id)
    assert ref.sha256 == hashlib.sha256(data).hexdigest() and ref.size_bytes == len(data) and ref.page_count == 1
    assert path.read_bytes() == data
    if os.name == 'nt':
        from windows_acl import assert_current_user_only
        assert_current_user_only(path)
    else:
        assert oct(path.stat().st_mode & 0o777) == "0o600"


def test_oversized_upload_rejected_and_nothing_kept(env):
    with pytest.raises(UploadTooLarge):
        upload(env, make_pdf([(INVOICE_LINES, False)]), limit=100)
    assert leftover_files(env) == []


@pytest.mark.parametrize("data,msg", [(b"hello world", "signature"), (b"%PDF-1.4\ngarbage", "parsed"), (b"", "signature")])
def test_malformed_or_non_pdf_rejected(env, data, msg):
    with pytest.raises(UnsupportedDocument, match=msg):
        upload(env, data)
    assert leftover_files(env) == []


def test_encrypted_pdf_rejected(env):
    w = PdfWriter()
    w.add_blank_page(100, 100)
    w.encrypt("pw")
    buf = io.BytesIO()
    w.write(buf)
    with pytest.raises(UnsupportedDocument, match="encrypted"):
        upload(env, buf.getvalue())


def test_traversal_symlink_and_unknown_artifacts_not_found(env, tmp_path):
    ref = upload(env, make_pdf([(INVOICE_LINES, False)]))
    for bad in ("../../etc/passwd", "art_" + "0" * 32, ref.artifact_id + "/../x"):
        with pytest.raises(NotFound):
            artifact_path(env[1], bad)


def test_actual_symlink_artifact_is_rejected(env, tmp_path):
    # Keep traversal/unknown-artifact assertions in the preceding test active
    # even if this account cannot create the real symlink fixture.
    env[1].mkdir(parents=True, exist_ok=True)
    outside = tmp_path / "outside.pdf"
    outside.write_bytes(b"%PDF-1.4")
    link_id = "art_" + "f" * 32
    from link_helpers import file_link
    file_link(env[1] / f"{link_id}.pdf", outside)
    with pytest.raises(NotFound):
        artifact_path(env[1], link_id)


def test_wrong_case_artifact_not_found(env):
    ref = upload(env, make_pdf([(INVOICE_LINES, False)]), case_id="CASE-OTHER-1")
    with pytest.raises(NotFound):
        submit_claim(*env, pdf_claim(ref.artifact_id))


# --- extraction ------------------------------------------------------------

def test_pdf_claim_extracts_draft_with_page_spans(env):
    ref = upload(env, make_pdf([(INVOICE_LINES, False)]))
    state = submit_claim(*env, pdf_claim(ref.artifact_id))
    assert state.execution_state == ExecutionState.AWAITING_INPUT_CONFIRMATION and state.draft_version == 1
    draft = load_draft(env[0], state.case_id, 1)
    assert draft.gaps == [] and len(draft.invoice["line_items"]) == 3
    assert draft.invoice["stated_total"] == "11728.89" and draft.invoice["tax_rate"] == "0.0825"
    assert {f.field for f in draft.fields} >= {"line:L1", "stated_total"} and all(f.page_number == 1 for f in draft.fields)
    assert InvoicePayload.model_validate(draft.invoice) == InvoicePayload.model_validate_json(
        json.dumps(json.loads((FIX / "ClaimInput__structured_ready.json").read_text())["invoice"]))


def test_short_valid_pdf_is_low_text_but_accepted(env):
    ref = upload(env, make_pdf([(["LINE A | Nail | 1 | each | 2.00 | 2.00", "TOTAL 2.00"], False)]))
    draft = load_draft(env[0], submit_claim(*env, pdf_claim(ref.artifact_id)).case_id, 1)
    assert draft.pages[0].low_text and "low-text signal" in draft.warnings[0]
    assert len(draft.invoice["line_items"]) == 1 and draft.gaps == []


def test_image_only_pdf_has_gaps(env):
    ref = upload(env, make_pdf([([], True)]))
    draft = load_draft(env[0], submit_claim(*env, pdf_claim(ref.artifact_id)).case_id, 1)
    assert draft.pages[0].has_images and draft.pages[0].text_chars == 0
    assert "no invoice line items found" in draft.gaps and "invoice total not found" in draft.gaps


def test_mixed_page_pdf_diagnoses_each_page(env):
    ref = upload(env, make_pdf([(INVOICE_LINES, False), ([], True)]))
    draft = load_draft(env[0], submit_claim(*env, pdf_claim(ref.artifact_id)).case_id, 1)
    assert [(p.low_text, p.has_images) for p in draft.pages] == [(False, False), (True, True)]
    assert draft.gaps == [] and any(w.startswith("page 2: contains images") for w in draft.warnings)


# --- confirmation state machine ---------------------------------------------

def submitted(env, pages=None):
    ref = upload(env, make_pdf(pages or [(INVOICE_LINES, False)]))
    state = submit_claim(*env, pdf_claim(ref.artifact_id))
    return state, load_draft(env[0], state.case_id, 1)


def test_investigation_blocked_until_confirmed(env):
    state, _ = submitted(env)
    with pytest.raises(ConfirmationRequired):
        investigation_inputs(env[0], state.case_id)
    with pytest.raises(ValueError, match="not confirmed"):
        build_packet(pdf_claim(state.artifact_id), [])


def test_confirm_then_investigate_survives_restart(env, tmp_path):
    state, draft = submitted(env)
    done = confirm_invoice(env[0], confirm_req(state, draft.invoice))
    assert done.execution_state == ExecutionState.VALIDATED and done.version == 2 and done.confirmed_invoice_version == 1
    conn2 = connect(tmp_path / "db.sqlite3")  # simulated process restart
    claim, invoice, v = investigation_inputs(conn2, state.case_id)
    assert v == 1 and build_packet(claim, [], invoice).arithmetic.status == "CONSISTENT"


def test_identical_replay_returns_recorded_response(env):
    state, draft = submitted(env)
    req = confirm_req(state, draft.invoice)
    first = confirm_invoice(env[0], req)
    assert confirm_invoice(env[0], req) == first
    assert env[0].execute("SELECT COUNT(*) FROM confirmed_invoices").fetchone()[0] == 1


def test_action_reuse_with_changed_payload_conflicts(env):
    state, draft = submitted(env)
    confirm_invoice(env[0], confirm_req(state, draft.invoice))
    changed = {**draft.invoice, "stated_total": "1.00"}
    with pytest.raises(Conflict, match="different request"):
        confirm_invoice(env[0], confirm_req(state, changed, note="changed"))


def test_repeated_confirmation_with_new_action_rejected(env):
    state, draft = submitted(env)
    confirm_invoice(env[0], confirm_req(state, draft.invoice))
    with pytest.raises(Conflict, match="not awaiting confirmation"):
        confirm_invoice(env[0], confirm_req(state, draft.invoice, action_id="act-confirm-0002"))


def test_altered_draft_reference_and_stale_version_rejected(env):
    state, draft = submitted(env)
    forged = confirm_req(state, draft.invoice).model_copy(update={"draft_version": 7})
    with pytest.raises(Conflict, match="current draft"):
        confirm_invoice(env[0], forged)
    with pytest.raises(Conflict, match="stale"):
        confirm_invoice(env[0], confirm_req(state, draft.invoice).model_copy(update={"expected_case_version": 9}))


def test_edits_require_note_and_preserve_before_after(env):
    state, draft = submitted(env)
    edited = {**draft.invoice, "stated_total": "11728.90"}
    with pytest.raises(IntakeError, match="discrepancy_note"):
        confirm_invoice(env[0], confirm_req(state, edited))
    confirm_invoice(env[0], confirm_req(state, edited, note="contractor corrected total by phone"))
    row = env[0].execute("SELECT invoice_json, discrepancy_note, draft_version FROM confirmed_invoices").fetchone()
    assert json.loads(row[0])["stated_total"] == "11728.90" and row[1].startswith("contractor") and row[2] == 1
    assert load_draft(env[0], state.case_id, 1).invoice["stated_total"] == "11728.89"  # original extraction kept


def test_image_only_needs_manual_entry_with_note(env):
    state, _ = submitted(env, [([], True)])
    manual = json.loads((FIX / "ClaimInput__structured_ready.json").read_text())["invoice"]
    with pytest.raises(IntakeError):
        confirm_invoice(env[0], confirm_req(state, manual))
    assert confirm_invoice(env[0], confirm_req(state, manual, note="typed from paper invoice")).execution_state == ExecutionState.VALIDATED


def test_amendment_creates_new_invoice_version(env):
    state, draft = submitted(env)
    done = confirm_invoice(env[0], confirm_req(state, draft.invoice))
    ref2 = upload(env, make_pdf([([line.replace("$11,728.89", "$11,800.00") for line in INVOICE_LINES], False)]))
    amended = redraft(*env, state.case_id, ref2.artifact_id, done.version)
    assert amended.execution_state == ExecutionState.AWAITING_INPUT_CONFIRMATION and amended.draft_version == 2
    with pytest.raises(ConfirmationRequired):
        investigation_inputs(env[0], state.case_id)
    draft2 = load_draft(env[0], state.case_id, 2)
    final = confirm_invoice(env[0], confirm_req(amended, draft2.invoice, action_id="act-confirm-0002"))
    assert final.confirmed_invoice_version == 2
    totals = [r[0] for r in env[0].execute(
        "SELECT json_extract(invoice_json, '$.stated_total') FROM confirmed_invoices ORDER BY invoice_version")]
    assert totals == ["11728.89", "11800.00"]


def test_structured_claim_is_validated_immediately_and_duplicate_rejected(env):
    claim = ClaimInput.model_validate_json((FIX / "ClaimInput__structured_ready.json").read_text())
    assert submit_claim(*env, claim).execution_state == ExecutionState.VALIDATED
    assert investigation_inputs(env[0], claim.case_id)[2] == 1
    with pytest.raises(Conflict, match="already exists"):
        submit_claim(*env, claim)


def test_structured_amendment_creates_new_version_and_checks_state(env):
    claim = ClaimInput.model_validate_json((FIX / "ClaimInput__structured_ready.json").read_text())
    state = submit_claim(*env, claim)
    amended_invoice = InvoicePayload.model_validate({**claim.invoice.model_dump(), "stated_total": "11800.00"})
    with pytest.raises(Conflict, match="stale"):
        amend_structured_invoice(env[0], claim.case_id, amended_invoice, state.version + 5)
    new = amend_structured_invoice(env[0], claim.case_id, amended_invoice, state.version)
    assert new.version == 2 and new.confirmed_invoice_version == 2
    _, invoice, v = investigation_inputs(env[0], claim.case_id)
    assert v == 2 and str(invoice.stated_total) == "11800.00"
    totals = [r[0] for r in env[0].execute(
        "SELECT json_extract(invoice_json, '$.stated_total') FROM confirmed_invoices ORDER BY invoice_version")]
    assert totals == ["11728.89", "11800.00"]

    investigating = load_case(env[0], claim.case_id).model_copy(update={"execution_state": ExecutionState.INVESTIGATING})
    env[0].execute("UPDATE cases SET state_json = ? WHERE case_id = ?", (investigating.model_dump_json(), claim.case_id))
    with pytest.raises(Conflict, match="INVESTIGATING"):
        amend_structured_invoice(env[0], claim.case_id, claim.invoice, new.version)


def test_pdf_case_cannot_use_structured_amendment(env):
    state, draft = submitted(env)
    with pytest.raises(Conflict, match="redraft"):
        amend_structured_invoice(env[0], state.case_id, InvoicePayload.model_validate(draft.invoice), state.version)

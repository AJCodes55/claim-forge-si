"""A recommendation must be durably bound to the case before human review."""
import json
from contextlib import closing
from pathlib import Path

import pytest

from adjudicator.contracts.schemas import ClaimInput, ReviewAction, utcnow
from adjudicator.ingestion.errors import Conflict, ConfirmationRequired
from adjudicator.ingestion.intake import amend_structured_invoice, load_case, submit_claim
from adjudicator.llm.client import FakeModelClient, ModelReply
from adjudicator.storage.db import connect
from adjudicator.storage.ledger import LedgerNotFound, list_evidence, load_result
from adjudicator.workflows.investigation import investigate_case, review_case

FIX = Path(__file__).parent / 'fixtures'
READY = '{"proposed_outcome":"READY_FOR_REVIEW","findings":[],"unresolved_issues":[]}'


@pytest.fixture
def env(tmp_path):
    path = tmp_path / 'case.sqlite3'
    conn = connect(path)
    claim = ClaimInput.model_validate_json((FIX / 'contracts/ClaimInput__structured_ready.json').read_text())
    state = submit_claim(conn, tmp_path / 'uploads', claim)
    yield conn, path, claim, state
    conn.close()


def run(env, client=None, **changes):
    from pydantic import TypeAdapter
    from adjudicator.contracts.schemas import PolicyChunk
    conn, _, claim, state = env
    client = client or FakeModelClient([ModelReply(ok=True, model_id='fake', content=READY)])
    chunks = TypeAdapter(list[PolicyChunk]).validate_json((FIX / 'policy_chunks_synthetic.json').read_text())
    kwargs = dict(case_id=claim.case_id, run_id='run-lifecycle', expected_case_version=state.version,
                  client_factory=lambda: client, chunks=chunks)
    return investigate_case(conn, **{**kwargs, **changes})


def action(case, decision='ACCEPT_RECOMMENDATION', **changes):
    return ReviewAction.model_validate(dict(action_id='review-action-001', case_id=case.case_id, run_id=case.run_id,
        expected_case_version=case.version, reviewer_id='synthetic-reviewer', decision=decision,
        submitted_at=utcnow(), **changes))


def test_investigation_persists_review_gate_after_restart_and_binds_versions(env):
    conn, path, claim, state = env
    amended = amend_structured_invoice(conn, claim.case_id, claim.invoice, state.version)
    result = run(env, expected_case_version=amended.version)
    with closing(connect(path)) as restarted:
        case = load_case(restarted, claim.case_id)
        assert case.execution_state == 'AWAITING_REVIEW'
        assert case.version == amended.version + 2
        assert result.case_version == amended.version + 1
        assert case.run_id == result.run_id and case.triage_outcome == result.triage_outcome
        assert case.counters == result.counters and case.stop_reason == result.stop_reason
        assert set(case.evidence_ids) == {e.evidence_id for e in list_evidence(restarted, case_id=case.case_id, run_id=case.run_id)}
        assert len(case.required_checks) == 6
        assert load_result(restarted, case_id=case.case_id, run_id=case.run_id) == result


@pytest.mark.parametrize('reply', [ModelReply(ok=False, model_id='fake', error_kind='UNAVAILABLE', error='synthetic'),
                                  ModelReply(ok=True, model_id='fake', content='invalid JSON')])
def test_typed_model_failure_is_preserved_for_review(env, reply):
    result = run(env, FakeModelClient([reply]))
    case = load_case(env[0], env[2].case_id)
    assert case.execution_state == 'AWAITING_REVIEW'
    assert case.stop_reason in {'MODEL_UNAVAILABLE', 'MODEL_INVALID_OUTPUT'}
    assert load_result(env[0], case_id=case.case_id, run_id=case.run_id) == result


def test_stale_start_and_policy_mismatch_do_not_create_client(env):
    def forbidden():
        raise AssertionError('must not create client')
    with pytest.raises(Conflict):
        run(env, expected_case_version=99, client_factory=forbidden)
    assert load_case(env[0], env[2].case_id) == env[3]
    from adjudicator.contracts.schemas import PolicyChunk
    chunk = PolicyChunk(chunk_id='wrong', policy_id='wrong', policy_version='v1', page_number=1, text='Synthetic policy passage')
    with pytest.raises(ValueError, match='policy'):
        run(env, chunks=[chunk], client_factory=forbidden)
    assert load_case(env[0], env[2].case_id) == env[3]


def test_unexpected_failure_preserves_preparation_and_marks_failed(env):
    def broken():
        raise RuntimeError('synthetic factory failure')
    with pytest.raises(RuntimeError, match='synthetic factory failure'):
        run(env, client_factory=broken)
    case = load_case(env[0], env[2].case_id)
    assert case.execution_state == 'FAILED' and case.triage_outcome is None
    assert list_evidence(env[0], case_id=case.case_id, run_id=case.run_id)
    with pytest.raises(LedgerNotFound):
        load_result(env[0], case_id=case.case_id, run_id=case.run_id)


@pytest.mark.parametrize('decision,extra', [('ACCEPT_RECOMMENDATION', {}),
    ('OVERRIDE_OUTCOME', {'final_outcome':'NEEDS_INFORMATION', 'reason':'Synthetic missing documentation'})])
def test_only_explicit_review_completes_and_replay_is_idempotent(env, decision, extra):
    result = run(env)
    case = load_case(env[0], env[2].case_id)
    req = action(case, decision, **extra)
    done = review_case(env[0], req)
    assert done.execution_state == 'COMPLETED' and done.review_history[-1] == req
    assert done.triage_outcome == extra.get('final_outcome', result.triage_outcome)
    assert review_case(env[0], req) == done
    with pytest.raises(Conflict):
        review_case(env[0], req.model_copy(update={'reviewer_id':'different'}))
    assert load_result(env[0], case_id=case.case_id, run_id=case.run_id) == result


def test_request_more_evidence_records_question_without_repeating_calls(env):
    client = FakeModelClient([ModelReply(ok=True, model_id='fake', content=READY, usage={'total_tokens': 25})])
    result = run(env, client)
    case = load_case(env[0], env[2].case_id)
    resumed = review_case(env[0], action(case, 'REQUEST_MORE_EVIDENCE', followup_question='Provide synthetic roof photographs'))
    assert resumed.execution_state == 'INVESTIGATING'
    assert resumed.triage_outcome is None and resumed.stop_reason is None
    assert resumed.review_history[-1].followup_question and len(client.calls) == 1
    assert load_result(env[0], case_id=case.case_id, run_id=case.run_id) == result
    with pytest.raises(ConfirmationRequired):
        run(env, expected_case_version=resumed.version, run_id='run-resume')


def test_wrong_run_stale_review_and_missing_saved_result_fail_closed(env):
    run(env)
    case = load_case(env[0], env[2].case_id)
    for change in ({'run_id':'wrong'}, {'expected_case_version':1}):
        req = action(case).model_copy(update=change)
        with pytest.raises(Conflict):
            review_case(env[0], req)
    env[0].execute('UPDATE evidence_runs SET result_json=NULL WHERE run_id=?', (case.run_id,))
    with pytest.raises(LedgerNotFound):
        review_case(env[0], action(case))
    assert load_case(env[0], case.case_id) == case


def test_concurrent_newer_state_prevents_late_result_and_failure_overwrite(env):
    conn, _, claim, _ = env
    class CancelDuringCall(FakeModelClient):
        def complete(self, *args, **kwargs):
            case = load_case(conn, claim.case_id)
            from adjudicator.ingestion.intake import _save_state
            from adjudicator.workflows.states import transition
            from adjudicator.storage.db import transaction
            with transaction(conn):
                _save_state(conn, transition(case, 'CANCELLED', version=case.version+1, stop_reason='USER_CANCELLED'), case.version)
            return super().complete(*args, **kwargs)
    client = CancelDuringCall([ModelReply(ok=True, model_id='fake', content=READY)])
    with pytest.raises(Conflict):
        run(env, client)
    case = load_case(conn, claim.case_id)
    assert case.execution_state == 'CANCELLED' and case.stop_reason == 'USER_CANCELLED'
    with pytest.raises(LedgerNotFound):
        load_result(conn, case_id=case.case_id, run_id=case.run_id)


def test_unconfirmed_pdf_is_blocked_then_confirmed_invoice_runs(env, tmp_path):
    import io
    from pdf_factory import INVOICE_LINES, make_pdf
    from adjudicator.ingestion.pdf import store_upload
    from adjudicator.ingestion.intake import confirm_invoice
    from adjudicator.contracts.schemas import PDFConfirmationRequest
    conn = env[0]
    root = tmp_path / 'uploads'
    raw = json.loads((FIX / 'contracts/ClaimInput__pdf_upload.json').read_text())
    artifact = store_upload(conn, root, raw['case_id'], io.BytesIO(make_pdf([(INVOICE_LINES, False)])), 10*1024*1024)
    claim = ClaimInput.model_validate({**raw, 'artifact_id':artifact.artifact_id})
    state = submit_claim(conn, root, claim)
    pdf_env = (conn, env[1], claim, state)
    def forbidden():
        raise AssertionError('PDF must be confirmed before client creation')
    with pytest.raises(ConfirmationRequired):
        run(pdf_env, client_factory=forbidden)
    assert load_case(conn, claim.case_id) == state
    confirmed = confirm_invoice(conn, PDFConfirmationRequest(action_id='confirm-lifecycle', case_id=claim.case_id,
        artifact_id=artifact.artifact_id, draft_version=state.draft_version, expected_case_version=state.version,
        confirmed_invoice=env[2].invoice, discrepancy_note='Synthetic confirmed fixture values'))
    result = run(pdf_env, expected_case_version=confirmed.version)
    assert result.case_version == confirmed.version + 1
    assert load_case(conn, claim.case_id).execution_state == 'AWAITING_REVIEW'


def test_review_gate_storage_failure_rolls_back_result_and_marks_failed(env, monkeypatch):
    import sqlite3
    from adjudicator.workflows import investigation
    original = investigation._save_state
    def reject_review(conn, new, version):
        if new.execution_state == 'AWAITING_REVIEW':
            raise sqlite3.OperationalError('synthetic persistence failure')
        return original(conn, new, version)
    monkeypatch.setattr(investigation, '_save_state', reject_review)
    with pytest.raises(sqlite3.OperationalError):
        run(env)
    case = load_case(env[0], env[2].case_id)
    assert case.execution_state == 'FAILED'
    with pytest.raises(LedgerNotFound):
        load_result(env[0], case_id=case.case_id, run_id=case.run_id)
    assert list_evidence(env[0], case_id=case.case_id, run_id=case.run_id)


def test_reused_run_id_cannot_restart_or_dispatch_again(env):
    run(env)
    case = load_case(env[0], env[2].case_id)
    amended = amend_structured_invoice(env[0], case.case_id, env[2].invoice, case.version)
    def forbidden():
        raise AssertionError('cannot redispatch an existing run')
    with pytest.raises(Conflict, match='already in use'):
        run(env, expected_case_version=amended.version, client_factory=forbidden)
    assert load_case(env[0], case.case_id) == amended


def test_wrong_scope_recommendation_cannot_enter_review(env, monkeypatch):
    from adjudicator.workflows import investigation
    original = investigation.run_mode
    def wrong_scope(*args, **kwargs):
        return original(*args, **kwargs).model_copy(update={'case_id':'wrong-case'})
    monkeypatch.setattr(investigation, 'run_mode', wrong_scope)
    with pytest.raises(Conflict, match='active case/run'):
        run(env)
    case = load_case(env[0], env[2].case_id)
    assert case.execution_state == 'FAILED'
    with pytest.raises(LedgerNotFound):
        load_result(env[0], case_id=case.case_id, run_id=case.run_id)

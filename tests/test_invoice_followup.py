"""Invoice requests cannot silently dispatch policy work or erase saved facts."""
import pytest

from adjudicator.contracts.enums import CheckStatus
from adjudicator.ingestion.errors import Conflict
from adjudicator.ingestion.intake import load_case
from adjudicator.storage.checks import list_checks
from adjudicator.storage.execution import load_execution
from adjudicator.storage.ledger import load_packet, load_result
from adjudicator.workflows.resume import resume_case
from test_resume import initial, queue, request


@pytest.mark.parametrize('mode', ['ONE_PASS_BASELINE', 'FIXED_SEQUENCE_CONTROL', 'DYNAMIC_ADAPTIVE_WORKFLOW'])
def test_invoice_followup_explains_saved_math_without_calls_or_policy_reset(tmp_path, monkeypatch, mode):
    conn, claim, original = initial(tmp_path, monkeypatch, mode=mode, invoice_mismatch=True)
    before = load_result(conn, case_id=claim.case_id, run_id=original.run_id).model_dump_json()
    checks = {r.check.name: r.check.status for r in list_checks(conn, case_id=claim.case_id, run_id=original.run_id)}
    waiting, action = queue(conn, claim.case_id, checks=['ARITHMETIC'])
    req = request(waiting, action, note=None)
    no_calls = lambda: pytest.fail('invoice-only work must not create a model client')
    result = resume_case(conn, req, client_factory=no_calls)
    assert result.prompt_version == 'invoice-clarification-v1'
    assert result.model_id is None
    assert result.triage_outcome == original.triage_outcome == 'FLAGGED_FOR_INVESTIGATION'
    assert result.arithmetic == original.arithmetic
    assert result.counters.model_calls == original.counters.model_calls
    assert result.counters.tokens_used == original.counters.tokens_used
    assert result.counters.tool_attempts == original.counters.tool_attempts
    assert result.counters.replans == original.counters.replans + 1
    assert {r.check.name: r.check.status for r in list_checks(conn, case_id=claim.case_id, run_id=result.run_id)} == checks
    assert {f.finding_id for f in result.findings} == {'rule-m1', 'invoice-clarification'}
    assert 'does not explain why' in result.findings[-1].summary
    assert not any(f.citations for f in result.findings)
    assert load_result(conn, case_id=claim.case_id, run_id=original.run_id).model_dump_json() == before
    assert resume_case(conn, req, client_factory=no_calls) == result
    parent = load_execution(conn, case_id=claim.case_id, run_id=original.run_id)
    child = load_execution(conn, case_id=claim.case_id, run_id=result.run_id)
    assert parent.budget.limits == child.budget.limits
    conn.close()


@pytest.mark.parametrize('checks', [['ARITHMETIC'], ['ARITHMETIC', 'WEATHER']])
def test_invoice_scope_rejects_consistent_bill_or_mixed_permission(tmp_path, monkeypatch, checks):
    conn, claim, _ = initial(tmp_path, monkeypatch, invoice_mismatch=len(checks)>1)
    before = load_case(conn, claim.case_id)
    with pytest.raises(Conflict, match='invoice-only plan'):
        queue(conn, claim.case_id, checks=checks)
    assert load_case(conn, claim.case_id) == before
    conn.close()


def test_budget_partial_result_keeps_code_proven_invoice_flag(tmp_path, monkeypatch):
    from adjudicator.workflows.baseline import partial_result
    from adjudicator.workflows.budget import RunBudget
    conn, claim, original = initial(tmp_path, monkeypatch, invoice_mismatch=True)
    packet = load_packet(conn, case_id=claim.case_id, run_id=original.run_id)
    budget = RunBudget(max_tokens=1)
    budget.reason = 'BUDGET_TOKENS_EXHAUSTED'
    result = partial_result(packet, case_id=claim.case_id, run_id='run-partial',
                            workflow_mode=original.workflow_mode, budget=budget)
    assert result.triage_outcome == 'FLAGGED_FOR_INVESTIGATION'
    assert [f.finding_id for f in result.findings] == ['rule-m1']
    assert result.arithmetic == original.arithmetic
    conn.close()


def test_invoice_only_rejects_new_facts_before_claiming_child(tmp_path, monkeypatch):
    conn, claim, _ = initial(tmp_path, monkeypatch, invoice_mismatch=True)
    waiting, action = queue(conn, claim.case_id, checks=['ARITHMETIC'])
    with pytest.raises(Conflict, match='no new facts'):
        resume_case(conn, request(waiting, action, note='The contractor states there was additional labor.'),
                    client_factory=lambda: pytest.fail('no model'))
    assert load_case(conn, claim.case_id) == waiting
    assert conn.execute('SELECT COUNT(*) FROM evidence_runs').fetchone()[0] == 1
    conn.close()


def test_invoice_only_preserves_supported_check_with_its_original_proof(tmp_path, monkeypatch):
    from adjudicator.contracts.schemas import Finding, FindingSupportAssessment, PolicyCitation, BudgetCounters, utcnow
    from adjudicator.storage.assessments import save_assessment, list_assessments
    from adjudicator.storage.checks import get_check, record_check
    from adjudicator.storage.ledger import list_evidence
    from adjudicator.verification.policy import finding_key
    from adjudicator.workflows import investigation
    validator = investigation.validate_policy_result

    def with_synthetic_proof(conn, result, index, **kwargs):
        result, audits = validator(conn, result, index, **kwargs)
        scope = dict(case_id=result.case_id, run_id=result.run_id)
        packet = load_packet(conn, **scope)
        entry = next(e for e in list_evidence(conn, **scope) if e.kind == 'POLICY_EXCERPT')
        citation = PolicyCitation(evidence_id=entry.evidence_id, policy_id=packet.policy_id,
            policy_version=packet.policy_version, page_number=entry.payload['page_number'],
            chunk_id=entry.payload['chunk_id'], section=entry.payload['section'],
            excerpt=entry.payload['text'], location_verified=True, support_status='SUPPORTED',
            support_method='synthetic-test-verifier')
        finding = Finding(finding_id='synthetic-policy-proof', category='COVERAGE',
            summary='Synthetic fixture assertion for inheritance testing.', evidence_ids=[entry.evidence_id], citations=[citation])
        audit = FindingSupportAssessment(**scope, verification_id='verify-synthetic-inheritance',
            packet_hash=packet.packet_hash, finding_key=finding_key(finding), finding=finding,
            source_hash='a'*64, support_status='SUPPORTED', method='COURSE_MODEL', verifier_version='test-fixture-v1',
            rationale='Synthetic supported audit fixture, not a real policy assessment.',
            context_evidence_ids=[entry.evidence_id], counters=BudgetCounters(model_calls=1, tokens_used=1),
            model_id='synthetic-verifier', assessed_at=utcnow())
        save_assessment(conn, audit)
        current = get_check(conn, name='POLICY_COVERAGE', **scope)
        record_check(conn, current.check.model_copy(update={'status':CheckStatus.SATISFIED, 'evidence_ids':[entry.evidence_id]}),
            expected_revision=current.revision, attempt_id='synthetic-supported-check', questions=current.questions, **scope)
        result.findings.append(finding)
        return result, audits

    monkeypatch.setattr(investigation, 'validate_policy_result', with_synthetic_proof)
    conn, claim, original = initial(tmp_path, monkeypatch, invoice_mismatch=True)
    waiting, action = queue(conn, claim.case_id, checks=['ARITHMETIC'])
    result = resume_case(conn, request(waiting, action, note=None),
                         client_factory=lambda: pytest.fail('no semantic recheck for saved invoice explanation'))
    assert get_check(conn, case_id=claim.case_id, run_id=result.run_id, name='POLICY_COVERAGE').check.status == 'SATISFIED'
    before = list_assessments(conn, case_id=claim.case_id, run_id=original.run_id)[0]
    inherited = list_assessments(conn, case_id=claim.case_id, run_id=result.run_id)[0]
    assert inherited.assessed_at == before.assessed_at
    assert inherited.finding == before.finding
    assert inherited.counters == before.counters
    assert any('Inherited from' in note for note in inherited.limitations)
    conn.close()

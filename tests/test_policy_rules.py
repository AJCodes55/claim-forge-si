"""Option A (D-038): declarations-based C3/C5/M2 in code; citation checker completes C2/C4 and M3 in fixed/dynamic."""
import json
import re
from datetime import date, timedelta
from pathlib import Path
import pytest
from pydantic import ValidationError
from adjudicator.contracts.schemas import ClaimInput, PolicyDeclarations, RequiredCheck, ToolResult, utcnow
from adjudicator.ingestion.errors import IntakeError
from adjudicator.ingestion.intake import submit_claim
from adjudicator.llm.client import FakeModelClient, ModelReply
from adjudicator.retrieval.policy import load_policy
from adjudicator.retrieval.questions import retrieve_questions
from adjudicator.storage.checks import get_check, record_check
from adjudicator.storage.db import connect
from adjudicator.storage.ledger import LedgerError
from adjudicator.workflows import engine
from adjudicator.workflows.investigation import investigate_case
ROOT = Path(__file__).parents[1]
CLAIM = ClaimInput.model_validate_json((ROOT / 'tests/fixtures/contracts/ClaimInput__structured_ready.json').read_text())
INCIDENT = CLAIM.incident_time.date()
@pytest.fixture(scope='module')
def index():
    return load_policy(ROOT / 'configs/policy_manifest.json')
def declarations(start=INCIDENT - timedelta(days=100), end=INCIDENT + timedelta(days=200), deductible='2500.00'):
    return PolicyDeclarations(case_id=CLAIM.case_id, policy_period_start=start, policy_period_end=end,
                              deductible_all_perils=deductible)
def eid(chunk):
    return 'ev_pol_' + re.sub(r'[^a-z0-9_]', '_', chunk.chunk_id.lower())
def excerpts(index, check):
    """First retrieved excerpt of each section the check retrieved, in the same order the packet uses."""
    retrieval = retrieve_questions(index, policy_id=CLAIM.policy_id, policy_version=CLAIM.policy_version,
                                   sanitized_claim={'narrative': CLAIM.narrative})
    by_section = {}
    for q in retrieval.questions:
        if q.check_name == check:
            for chunk in q.excerpts:
                by_section.setdefault(chunk.section, chunk)
    return list(by_section.values())
def finding(category, chunks, summary):
    return {'category': category, 'summary': summary, 'evidence_ids': [eid(c) for c in chunks],
            'citations': [{'evidence_id': eid(c), 'excerpt': ' '.join(c.text.split())[:120]} for c in chunks]}
def reply(payload):
    return ModelReply(ok=True, model_id='fake', content=json.dumps(payload), usage={'total_tokens': 100})
def recommendation(*findings):
    return reply({'proposed_outcome': 'READY_FOR_REVIEW', 'findings': list(findings), 'unresolved_issues': []})
def judgment(status='SUPPORTED'):
    return reply({'support_status': status, 'rationale': 'synthetic judgment', 'missing_conditions': []})
def run(tmp_path, monkeypatch, index, replies, mode='FIXED_SEQUENCE_CONTROL', decl='default', claim=CLAIM):
    monkeypatch.setattr(engine, 'fetch_wind', lambda *a, **k: ToolResult(tool_name='weather', attempt_id='att-wx-rules',
        evidence_id='ev_wx_rules', status='OK', data={'max_wind_gust_10m': 70}, started_at=utcnow(),
        completed_at=utcnow(), latency_ms=0))
    conn = connect(tmp_path / 'rules.sqlite3')
    case = submit_claim(conn, tmp_path / 'up', claim, declarations() if decl == 'default' else decl)
    client = FakeModelClient(list(replies))
    result = investigate_case(conn, case_id=case.case_id, run_id='run-rules', expected_case_version=case.version,
                              client_factory=lambda: client, index=index, workflow_mode=mode)
    status = {n: get_check(conn, case_id=case.case_id, run_id='run-rules', name=n).check
              for n in ('POLICY_COVERAGE', 'POLICY_EXCLUSIONS', 'POLICY_DEDUCTIBLE', 'POLICY_PERIOD')}
    return result, client, status, conn
def full_findings(index):
    return (finding('COVERAGE', excerpts(index, 'POLICY_COVERAGE')[:1], 'Wind tore shingles off the dwelling roof: direct physical loss.'),
            finding('NO_EXCLUSION', excerpts(index, 'POLICY_EXCLUSIONS'), 'The facts state sudden wind damage; no wear, neglect or workmanship cause is stated.'))
def test_fixed_mode_reaches_ready_when_every_check_is_proven(tmp_path, monkeypatch, index):
    result, client, checks, _ = run(tmp_path, monkeypatch, index, [recommendation(*full_findings(index)), judgment(), judgment()])
    assert len(client.calls) == 3 and result.counters.model_calls == 3
    assert {n: c.status for n, c in checks.items()} == dict.fromkeys(checks, 'SATISFIED')
    assert result.triage_outcome == 'READY_FOR_REVIEW', result.unresolved_issues
def test_baseline_never_calls_the_checker_and_stays_open(tmp_path, monkeypatch, index):
    result, client, checks, _ = run(tmp_path, monkeypatch, index, [recommendation(*full_findings(index)), judgment(), judgment()],
                                    mode='ONE_PASS_BASELINE')
    assert len(client.calls) == 1 and result.triage_outcome == 'NEEDS_INFORMATION'
    # Period/deductible are code checks shared by every mode; coverage/exclusions need the checker.
    assert checks['POLICY_PERIOD'].status == checks['POLICY_DEDUCTIBLE'].status == 'SATISFIED'
    assert checks['POLICY_COVERAGE'].status == checks['POLICY_EXCLUSIONS'].status == 'UNRESOLVED'
def test_no_exclusion_must_cite_every_retrieved_exclusion_section(tmp_path, monkeypatch, index):
    coverage, _ = full_findings(index)
    partial = finding('NO_EXCLUSION', excerpts(index, 'POLICY_EXCLUSIONS')[:1], 'No wear and tear cause is stated.')
    result, _, checks, _ = run(tmp_path, monkeypatch, index, [recommendation(coverage, partial), judgment(), judgment()])
    assert checks['POLICY_COVERAGE'].status == 'SATISFIED' and checks['POLICY_EXCLUSIONS'].status == 'UNRESOLVED'
    assert result.triage_outcome == 'NEEDS_INFORMATION'
def test_unsupported_judgment_leaves_coverage_open(tmp_path, monkeypatch, index):
    result, _, checks, _ = run(tmp_path, monkeypatch, index, [recommendation(*full_findings(index)), judgment('UNSUPPORTED'), judgment()])
    assert checks['POLICY_COVERAGE'].status == 'UNRESOLVED' and result.triage_outcome == 'NEEDS_INFORMATION'
def test_supported_excluded_cause_flags_m3(tmp_path, monkeypatch, index):
    wear = [c for c in excerpts(index, 'POLICY_EXCLUSIONS') if c.page_number == 9][:1]
    m3 = finding('EXCLUSION', wear, 'The narrative states "the roof has leaked for months"; wear and tear is excluded.')
    leaking = CLAIM.model_copy(update={'narrative': CLAIM.narrative + ' The roof has leaked for months.'})
    result, _, _, _ = run(tmp_path, monkeypatch, index, [recommendation(m3), judgment()], claim=leaking)
    assert result.triage_outcome == 'FLAGGED_FOR_INVESTIGATION'
    assert any(f.category == 'EXCLUSION' for f in result.findings)
def test_supported_exclusion_without_a_stated_cause_does_not_flag(tmp_path, monkeypatch, index):
    weather = [c for c in excerpts(index, 'POLICY_EXCLUSIONS') if c.page_number == 12][-1:]
    misread = finding('EXCLUSION', weather, 'The weather conditions exclusion applies to this wind loss.')
    result, _, _, _ = run(tmp_path, monkeypatch, index, [recommendation(misread), judgment()])
    assert result.triage_outcome == 'NEEDS_INFORMATION'
    assert any('M3 not applied' in e for e in result.validation_errors)
def test_unverified_excluded_cause_does_not_flag(tmp_path, monkeypatch, index):
    wear = [c for c in excerpts(index, 'POLICY_EXCLUSIONS') if c.page_number == 9][:1]
    m3 = finding('EXCLUSION', wear, 'The roof is old, so wear and tear applies.')
    result, _, _, _ = run(tmp_path, monkeypatch, index, [recommendation(m3), judgment('UNKNOWN')])
    assert result.triage_outcome == 'NEEDS_INFORMATION' and not result.findings
def test_incident_outside_declared_period_flags_m2_in_every_mode(tmp_path, monkeypatch, index):
    late = declarations(start=INCIDENT - timedelta(days=400), end=INCIDENT - timedelta(days=35))
    result, client, checks, _ = run(tmp_path, monkeypatch, index, [recommendation()], mode='ONE_PASS_BASELINE', decl=late)
    assert result.triage_outcome == 'FLAGGED_FOR_INVESTIGATION' and len(client.calls) == 1
    assert (result.findings[0].finding_id, result.findings[0].evidence_ids) == ('rule-m2', ['ev_decl'])
    assert checks['POLICY_PERIOD'].status == 'SATISFIED'  # the check completed; M2 decides materiality
def test_period_boundaries_are_inclusive(tmp_path, monkeypatch, index):
    result, _, _, _ = run(tmp_path, monkeypatch, index, [recommendation()], mode='ONE_PASS_BASELINE',
                          decl=declarations(start=INCIDENT - timedelta(days=365), end=INCIDENT))
    assert result.triage_outcome != 'FLAGGED_FOR_INVESTIGATION'
def test_missing_declarations_leave_period_and_deductible_open(tmp_path, monkeypatch, index):
    result, _, checks, _ = run(tmp_path, monkeypatch, index, [recommendation()], mode='ONE_PASS_BASELINE', decl=None)
    assert checks['POLICY_PERIOD'].note == checks['POLICY_DEDUCTIBLE'].note == 'Declarations were not provided at submission.'
    assert checks['POLICY_PERIOD'].status == 'UNRESOLVED' and result.triage_outcome == 'NEEDS_INFORMATION'
def test_undeclared_deductible_amount_stays_open(tmp_path, monkeypatch, index):
    _, _, checks, _ = run(tmp_path, monkeypatch, index, [recommendation()], mode='ONE_PASS_BASELINE', decl=declarations(deductible=None))
    assert checks['POLICY_DEDUCTIBLE'].status == 'UNRESOLVED' and checks['POLICY_PERIOD'].status == 'SATISFIED'
def test_registry_rejects_coverage_satisfied_without_a_supported_assessment(tmp_path, monkeypatch, index):
    _, _, checks, conn = run(tmp_path, monkeypatch, index, [recommendation()], mode='ONE_PASS_BASELINE')
    current = get_check(conn, case_id=CLAIM.case_id, run_id='run-rules', name='POLICY_COVERAGE')
    with pytest.raises(LedgerError, match='supported assessment'):
        record_check(conn, RequiredCheck(name='POLICY_COVERAGE', status='SATISFIED', evidence_ids=current.check.evidence_ids),
                     case_id=CLAIM.case_id, run_id='run-rules', attempt_id='att-forged', expected_revision=current.revision)
def test_declarations_are_validated_and_bound_to_their_case(tmp_path):
    with pytest.raises(ValidationError):
        PolicyDeclarations(case_id=CLAIM.case_id, policy_period_start=date(2025, 1, 1), policy_period_end=date(2024, 1, 1))
    with pytest.raises(IntakeError):
        submit_claim(connect(tmp_path / 'x.sqlite3'), tmp_path / 'up', CLAIM,
                     declarations().model_copy(update={'case_id': 'OTHER-CASE'}))
def test_cited_passage_is_added_to_evidence_ids_only_when_its_quote_binds(tmp_path, monkeypatch, index):
    coverage, exclusions = full_findings(index)
    coverage = {**coverage, 'evidence_ids': ['ev_arith']}  # model forgot the cited passage
    bad_quote = {**exclusions, 'evidence_ids': ['ev_arith'],
                 'citations': [{**exclusions['citations'][0], 'excerpt': 'paraphrased text that is not in the policy'}]}
    result, _, checks, _ = run(tmp_path, monkeypatch, index, [recommendation(coverage, bad_quote), judgment(), judgment()])
    bound = coverage['citations'][0]['evidence_id']
    assert checks['POLICY_COVERAGE'].status == 'SATISFIED'
    kept = next(f for f in result.findings if f.category == 'COVERAGE')
    assert kept.evidence_ids == ['ev_arith', bound]
    assert not any(f.category == 'NO_EXCLUSION' for f in result.findings)
    assert any('does not uniquely match' in e for e in result.validation_errors)
def test_citation_to_non_policy_evidence_is_still_rejected(tmp_path, monkeypatch, index):
    coverage, _ = full_findings(index)
    forged = {**coverage, 'citations': [{'evidence_id': 'ev_decl', 'excerpt': 'policy_period_start declared'}]}
    result, client, checks, _ = run(tmp_path, monkeypatch, index, [recommendation(forged), judgment()])
    assert checks['POLICY_COVERAGE'].status == 'UNRESOLVED'
    assert any('does not reference its policy evidence' in e for e in result.validation_errors)
def test_checker_only_runs_for_coverage_and_exclusion_findings(tmp_path, monkeypatch, index):
    coverage, exclusions = full_findings(index)
    deductible = finding('DEDUCTIBLE', excerpts(index, 'POLICY_DEDUCTIBLE'), 'A deductible applies to this loss.')
    result, client, checks, _ = run(tmp_path, monkeypatch, index, [recommendation(deductible, coverage, exclusions), judgment(), judgment()])
    # One recommendation plus exactly two checker calls; the deductible finding never reaches the model.
    assert len(client.calls) == 3 and result.triage_outcome == 'READY_FOR_REVIEW', result.unresolved_issues
    assert not any(f.category == 'DEDUCTIBLE' for f in result.findings)
    assert any('(DEDUCTIBLE) removed' in e for e in result.validation_errors)
def split_exclusions(index, categories=('NO_EXCLUSION',) * 3):
    return [finding(cat, [chunk], f'The facts do not state the cause excluded by the clause on page {chunk.page_number}.')
            for cat, chunk in zip(categories, excerpts(index, 'POLICY_EXCLUSIONS'))]
def test_three_per_clause_no_exclusion_findings_complete_the_check(tmp_path, monkeypatch, index):
    coverage, _ = full_findings(index)
    result, client, checks, _ = run(tmp_path, monkeypatch, index,
                                    [recommendation(coverage, *split_exclusions(index)), *[judgment()] * 4])
    assert len(client.calls) == 5 and checks['POLICY_EXCLUSIONS'].status == 'SATISFIED'
    assert result.triage_outcome == 'READY_FOR_REVIEW', result.unresolved_issues
def test_supported_exclusion_does_not_count_toward_no_exclusion(tmp_path, monkeypatch, index):
    coverage, _ = full_findings(index)
    mixed = split_exclusions(index, ('EXCLUSION', 'NO_EXCLUSION', 'NO_EXCLUSION'))
    leaking = CLAIM.model_copy(update={'narrative': CLAIM.narrative + ' The roof has leaked for months.'})
    result, _, checks, _ = run(tmp_path, monkeypatch, index, [recommendation(coverage, *mixed), *[judgment()] * 4], claim=leaking)
    assert checks['POLICY_EXCLUSIONS'].status == 'UNRESOLVED'
    assert result.triage_outcome == 'FLAGGED_FOR_INVESTIGATION'
def test_one_missing_clause_leaves_exclusions_open(tmp_path, monkeypatch, index):
    coverage, _ = full_findings(index)
    result, _, checks, _ = run(tmp_path, monkeypatch, index,
                               [recommendation(coverage, *split_exclusions(index)[:2]), *[judgment()] * 3])
    assert checks['POLICY_EXCLUSIONS'].status == 'UNRESOLVED' and result.triage_outcome == 'NEEDS_INFORMATION'
def test_quote_under_wrong_or_invented_id_is_rebound_to_its_only_source(tmp_path, monkeypatch, index):
    coverage, _ = full_findings(index)
    wrong = eid(excerpts(index, 'POLICY_EXCLUSIONS')[-1])
    moved = {**coverage, 'evidence_ids': [wrong], 'citations': [{**coverage['citations'][0], 'evidence_id': wrong}]}
    invented = {**coverage, 'summary': coverage['summary'] + ' (2)', 'evidence_ids': ['ev_arith'],
                'citations': [{**coverage['citations'][0], 'evidence_id': 'ev_pol_made_up'}]}
    result, _, checks, _ = run(tmp_path, monkeypatch, index, [recommendation(moved, invented), judgment(), judgment()])
    assert checks['POLICY_COVERAGE'].status == 'SATISFIED'
    assert sum('rebound from' in e for e in result.validation_errors) == 2
    right = coverage['citations'][0]['evidence_id']
    assert all(c.evidence_id == right for f in result.findings for c in f.citations)
def test_quote_found_in_several_excerpts_is_not_rebound(tmp_path, monkeypatch, index):
    coverage, _ = full_findings(index)
    common = 'We do not insure'
    assert sum(common in ' '.join(c.text.split()) for c in index.chunks) > 1  # precondition: ambiguous phrase
    vague = {**coverage, 'citations': [{'evidence_id': 'ev_arith', 'excerpt': common}]}
    result, _, checks, _ = run(tmp_path, monkeypatch, index, [recommendation(vague), judgment()])
    assert checks['POLICY_COVERAGE'].status == 'UNRESOLVED' and not any('rebound' in e for e in result.validation_errors)
def test_exclusion_checker_judges_the_category_not_the_model_summary(tmp_path, monkeypatch, index):
    wear = [c for c in excerpts(index, 'POLICY_EXCLUSIONS') if c.page_number == 9][:1]
    misfiled = finding('EXCLUSION', wear, 'Neglect is an exclusion, but the claim facts do not indicate neglect.')
    _, client, _, _ = run(tmp_path, monkeypatch, index, [recommendation(misfiled), judgment('UNSUPPORTED')])
    checker_prompt = client.calls[1]['user']
    assert 'state the cause of loss that the cited exclusion clause excludes' in checker_prompt
    assert 'do not indicate neglect' not in checker_prompt

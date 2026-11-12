"""PLAN 2I: trusted code, not the model, decides whether a run may be READY or FLAGGED."""
import json
from pathlib import Path
import pytest
from pydantic import TypeAdapter
from adjudicator.contracts.schemas import ClaimInput, PolicyChunk, ToolResult, utcnow
from adjudicator.ingestion.intake import submit_claim
from adjudicator.llm.client import FakeModelClient, ModelReply
from adjudicator.storage.db import connect
from adjudicator.storage.ledger import create_run
from adjudicator.verification.service import validate_policy_result
from adjudicator.workflows import engine
from adjudicator.workflows.baseline import build_packet, run_baseline
from adjudicator.workflows.investigation import investigate_case
FIX = Path(__file__).parent / 'fixtures'
READY = '{"proposed_outcome":"READY_FOR_REVIEW","findings":[],"unresolved_issues":[]}'
CHUNKS = TypeAdapter(list[PolicyChunk]).validate_json((FIX / 'policy_chunks_synthetic.json').read_text())
def reply(content=READY, usage=100):
    return ModelReply(ok=True, model_id='fake', content=content, usage={'total_tokens': usage})
def claim(fixture='structured_ready'):
    return ClaimInput.model_validate_json((FIX / f'contracts/ClaimInput__{fixture}.json').read_text())
def run(tmp_path, client, fixture='structured_ready', **kw):
    conn = connect(tmp_path / 'v.sqlite3')
    case = submit_claim(conn, tmp_path / 'up', claim(fixture))
    return investigate_case(conn, case_id=case.case_id, run_id='run-validate', expected_case_version=case.version,
                            client_factory=lambda: client, chunks=CHUNKS, **kw)
def ok_weather(monkeypatch):
    monkeypatch.setattr(engine, 'fetch_wind', lambda *a, **k: ToolResult(tool_name='weather', attempt_id='att-wx-ok',
        evidence_id='ev_wx_ok', status='OK', data={'max_wind_gust_10m': 60}, started_at=utcnow(), completed_at=utcnow(), latency_ms=0))
def test_model_ready_with_empty_unresolved_cannot_bypass_open_checks(tmp_path):
    result = run(tmp_path, FakeModelClient([reply()]))
    assert result.model_proposed_outcome == 'READY_FOR_REVIEW'
    assert result.triage_outcome == 'NEEDS_INFORMATION'
    issues = '\n'.join(result.unresolved_issues)
    assert 'WEATHER: PENDING' in issues and 'POLICY_COVERAGE: UNRESOLVED' in issues
def test_satisfied_weather_still_needs_policy_checks(tmp_path, monkeypatch):
    ok_weather(monkeypatch)
    result = run(tmp_path, FakeModelClient([reply()]), workflow_mode='FIXED_SEQUENCE_CONTROL')
    assert result.triage_outcome == 'NEEDS_INFORMATION'
    assert not any(i.startswith('WEATHER:') for i in result.unresolved_issues)
    assert any(i.startswith('POLICY_EXCLUSIONS:') for i in result.unresolved_issues)
def test_unrecorded_required_checks_are_gaps_not_passes(tmp_path):
    conn = connect(tmp_path / 'raw.sqlite3')
    packet = build_packet(claim(), CHUNKS)
    create_run(conn, packet, case_id=packet.source_case_id, run_id='run-nochecks', workflow_mode='ONE_PASS_BASELINE')
    raw = run_baseline(packet, FakeModelClient([reply()]), case_id=packet.source_case_id, run_id='run-nochecks')
    validated, _ = validate_policy_result(conn, raw, None)
    assert validated.triage_outcome == 'NEEDS_INFORMATION'
    assert sum('was not recorded' in i for i in validated.unresolved_issues) == 6
def test_m1_flag_carries_a_trusted_rule_finding(tmp_path):
    result = run(tmp_path, FakeModelClient([reply()]), fixture='structured_mismatch')
    assert result.triage_outcome == 'FLAGGED_FOR_INVESTIGATION'
    first = result.findings[0]
    assert (first.finding_id, first.category, first.evidence_ids) == ('rule-m1', 'INCONSISTENCY', ['ev_arith'])
    assert 'stated' in first.summary and 'expected' in first.summary
def test_model_supplied_materiality_flag_is_rejected_and_baseline_does_not_retry(tmp_path):
    forged = json.dumps({'proposed_outcome': 'FLAGGED_FOR_INVESTIGATION', 'unresolved_issues': [],
        'findings': [{'category': 'INCONSISTENCY', 'summary': 'forged', 'evidence_ids': ['ev_arith'],
                      'is_material_inconsistency': True}]})
    client = FakeModelClient([reply(forged), reply()])
    result = run(tmp_path, client)
    assert len(client.calls) == 1 and result.stop_reason == 'MODEL_INVALID_OUTPUT'
    assert result.triage_outcome == 'NEEDS_INFORMATION' and not result.findings
def test_nonbaseline_gets_one_bounded_correction_without_echoing_values(tmp_path, monkeypatch):
    ok_weather(monkeypatch)
    bad = '{"proposed_outcome":"APPROVE_NOW_XYZ","findings":[],"unresolved_issues":[]}'
    client = FakeModelClient([reply(bad), reply()])
    result = run(tmp_path, client, workflow_mode='FIXED_SEQUENCE_CONTROL')
    assert len(client.calls) == 2 and result.counters.model_calls == 2
    assert result.stop_reason == 'CHECKS_COMPLETED' and result.model_proposed_outcome == 'READY_FOR_REVIEW'
    correction = client.calls[1]['user'].split('<validation_errors>')[1]
    assert 'proposed_outcome' in correction and 'APPROVE_NOW_XYZ' not in correction
def test_repeated_invalid_output_stops_after_one_correction(tmp_path, monkeypatch):
    ok_weather(monkeypatch)
    client = FakeModelClient([reply('not json'), reply('still not json'), reply()])
    result = run(tmp_path, client, workflow_mode='DYNAMIC_ADAPTIVE_WORKFLOW')
    assert len(client.calls) == 2 and result.stop_reason == 'MODEL_INVALID_OUTPUT'
    assert result.triage_outcome == 'NEEDS_INFORMATION'
def test_correction_is_denied_when_usage_is_unknown(tmp_path, monkeypatch):
    ok_weather(monkeypatch)
    client = FakeModelClient([ModelReply(ok=True, model_id='fake', content='not json'), reply()])
    result = run(tmp_path, client, workflow_mode='FIXED_SEQUENCE_CONTROL')
    assert len(client.calls) == 1 and result.stop_reason == 'BUDGET_TOKENS_EXHAUSTED'
    assert result.triage_outcome == 'NEEDS_INFORMATION'

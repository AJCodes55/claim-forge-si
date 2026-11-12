"""All three modes reserve shared limits before dispatch and preserve honest partial work."""
import json
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from adjudicator.contracts.enums import WorkflowMode
from adjudicator.contracts.schemas import BudgetCounters, ClaimInput, PolicyChunk, PolicyQuestionResult, ToolResult, utcnow
from adjudicator.llm.client import FakeModelClient, ModelReply
from adjudicator.storage.checks import get_check, initialize_checks
from adjudicator.storage.db import connect
from adjudicator.storage.decisions import list_decisions
from adjudicator.storage.ledger import create_run, list_evidence
from adjudicator.workflows.baseline import build_packet
from adjudicator.workflows.budget import RunBudget
from adjudicator.workflows.engine import run_engine

FIX = Path(__file__).parent / 'fixtures'
SCOPE = dict(case_id='case-engine-budget', run_id='run-engine-budget')
READY = '{"proposed_outcome":"READY_FOR_REVIEW","findings":[],"unresolved_issues":[]}'


def setup(mode, *, complete=True, fixture='structured_ready'):
    claim = ClaimInput.model_validate_json((FIX / f'contracts/ClaimInput__{fixture}.json').read_text())
    chunks = TypeAdapter(list[PolicyChunk]).validate_json((FIX / 'policy_chunks_synthetic.json').read_text())
    questions = [PolicyQuestionResult(check_name=name, query='synthetic', chunk_ids=[chunks[0].chunk_id], excerpts=[chunks[0]])
        for name in ('POLICY_COVERAGE', 'POLICY_EXCLUSIONS', 'POLICY_DEDUCTIBLE', 'POLICY_PERIOD')] if complete else []
    packet = build_packet(claim, chunks, policy_provenance={'selections': [q.model_dump(mode='json') for q in questions]})
    conn = connect(':memory:')
    create_run(conn, packet, workflow_mode=mode, **SCOPE)
    initialize_checks(conn, **SCOPE)
    return conn, packet, claim


def model(usage=100):
    return FakeModelClient([ModelReply(ok=True, model_id='fake', content=READY, usage={'total_tokens': usage})])


def weather(status='OK'):
    return ToolResult(tool_name='weather', attempt_id='att-budget-weather', evidence_id='ev_budget_weather' if status == 'OK' else None,
        status=status, data={'max_wind_gust_10m': 35} if status == 'OK' else None,
        error=None if status == 'OK' else 'Synthetic unavailable weather',
        started_at=utcnow(), completed_at=utcnow(), latency_ms=0)


def execute(mode, env, client, **kwargs):
    conn, packet, claim = env
    return run_engine(mode, packet, client, conn=conn, claim=claim, **SCOPE, **kwargs)


def test_exact_preparation_tool_cap_allows_baseline_but_blocks_weather(monkeypatch):
    from adjudicator.workflows import engine
    calls = []
    monkeypatch.setattr(engine, 'fetch_wind', lambda *a, **k: calls.append(1) or weather())
    baseline = execute(WorkflowMode.ONE_PASS_BASELINE, setup(WorkflowMode.ONE_PASS_BASELINE), model(), max_tool_attempts=2)
    assert baseline.counters.tool_attempts == 2 and baseline.counters.model_calls == 1
    fixed_client = model()
    fixed = execute(WorkflowMode.FIXED_SEQUENCE_CONTROL, setup(WorkflowMode.FIXED_SEQUENCE_CONTROL), fixed_client, max_tool_attempts=2)
    assert fixed.stop_reason == 'BUDGET_TOOLS_EXHAUSTED' and fixed.counters.tool_attempts == 2
    assert not calls and not fixed_client.calls and fixed.unresolved_issues


def test_impossible_prepared_packet_cap_is_rejected_before_dispatch():
    with pytest.raises(ValueError, match='prepar'):
        execute(WorkflowMode.ONE_PASS_BASELINE, setup(WorkflowMode.ONE_PASS_BASELINE), model(), max_tool_attempts=1)


def test_zero_replans_allows_no_followup_but_blocks_action_selection(monkeypatch):
    from adjudicator.workflows import engine
    monkeypatch.setattr(engine, 'fetch_wind', lambda *a, **k: weather())
    no_gap = execute(WorkflowMode.DYNAMIC_ADAPTIVE_WORKFLOW, setup(WorkflowMode.DYNAMIC_ADAPTIVE_WORKFLOW), model(), max_replans=0)
    assert no_gap.counters.replans == 0 and no_gap.counters.model_calls == 1
    env = setup(WorkflowMode.DYNAMIC_ADAPTIVE_WORKFLOW, fixture='structured_mismatch')
    client = model()
    stopped = execute(WorkflowMode.DYNAMIC_ADAPTIVE_WORKFLOW, env, client, max_replans=0)
    assert stopped.stop_reason == 'BUDGET_REPLANS_EXHAUSTED'
    assert stopped.counters.tool_attempts == 3 and stopped.counters.replans == 0
    assert not client.calls and not list_decisions(env[0], **SCOPE)
    assert get_check(env[0], name='WEATHER', **SCOPE).check.status == 'SATISFIED'


def test_time_expiry_after_weather_preserves_completed_evidence_without_model(monkeypatch):
    from adjudicator.workflows import engine
    now = [0.0]
    budget = RunBudget(max_active_seconds=1, counters=BudgetCounters(tool_attempts=2, tokens_used=0), clock=lambda: now[0])
    calls = []
    def slow(*args, **kwargs):
        calls.append(kwargs['timeout_s'])
        now[0] = 1.1
        return weather()
    monkeypatch.setattr(engine, 'fetch_wind', slow)
    env = setup(WorkflowMode.FIXED_SEQUENCE_CONTROL)
    client = model()
    result = execute(WorkflowMode.FIXED_SEQUENCE_CONTROL, env, client, budget=budget)
    assert calls == [1.0] and result.stop_reason == 'BUDGET_TIME_EXHAUSTED'
    assert result.counters.tool_attempts == 3 and result.counters.active_ms == 1100
    assert not client.calls and result.weather['status'] == 'OK'
    assert any(e.evidence_id == 'ev_budget_weather' for e in list_evidence(env[0], **SCOPE))


def test_weather_deadline_shrinks_with_shared_active_time(monkeypatch):
    from adjudicator.workflows import engine
    now = [0.0]
    budget = RunBudget(max_active_seconds=10, counters=BudgetCounters(tool_attempts=2, tokens_used=0), clock=lambda: now[0])
    now[0] = 8.0
    seen = []
    def fetch(*args, **kwargs):
        seen.append(kwargs['timeout_s'])
        now[0] = 9.0
        return weather()
    class Client(FakeModelClient):
        def complete(self, *args, **kwargs):
            seen.append(kwargs['deadline_s'])
            return super().complete(*args, **kwargs)
    monkeypatch.setattr(engine, 'fetch_wind', fetch)
    client = Client([ModelReply(ok=True, model_id='fake', content=READY, usage={'total_tokens': 10})])
    result = execute(WorkflowMode.FIXED_SEQUENCE_CONTROL, setup(WorkflowMode.FIXED_SEQUENCE_CONTROL), client, budget=budget)
    assert seen == [2.0, 1.0]
    assert result.counters.tool_attempts == 3 and result.counters.model_calls == 1


def test_failed_weather_attempt_is_charged_before_partial_recommendation(monkeypatch):
    from adjudicator.workflows import engine
    monkeypatch.setattr(engine, 'fetch_wind', lambda *a, **k: weather('TIMEOUT'))
    env = setup(WorkflowMode.FIXED_SEQUENCE_CONTROL)
    result = execute(WorkflowMode.FIXED_SEQUENCE_CONTROL, env, model(), max_tool_attempts=3)
    assert result.counters.tool_attempts == 3 and result.counters.model_calls == 1
    assert result.triage_outcome == 'NEEDS_INFORMATION'
    assert get_check(env[0], name='WEATHER', **SCOPE).check.status == 'FAILED'


def test_targeted_retrieval_is_denied_before_call_and_keeps_weather(monkeypatch):
    from adjudicator.workflows import engine
    from adjudicator.retrieval.policy import load_policy
    index = load_policy(Path(__file__).parents[1] / 'configs/policy_manifest.json')
    monkeypatch.setattr(engine, 'fetch_wind', lambda *a, **k: weather())
    def forbidden(*args, **kwargs):
        raise AssertionError('exhausted tool budget must not retrieve')
    monkeypatch.setattr(engine, 'retrieve_questions', forbidden)
    env = setup(WorkflowMode.DYNAMIC_ADAPTIVE_WORKFLOW, complete=False)
    client = model()
    result = execute(WorkflowMode.DYNAMIC_ADAPTIVE_WORKFLOW, env, client, index=index, max_tool_attempts=3)
    assert result.stop_reason == 'BUDGET_TOOLS_EXHAUSTED'
    assert result.counters.tool_attempts == 3 and result.counters.replans == 1
    assert result.weather['status'] == 'OK' and not client.calls


def test_zero_token_allowance_stops_before_model_dispatch():
    env = setup(WorkflowMode.ONE_PASS_BASELINE)
    client = model()
    result = execute(WorkflowMode.ONE_PASS_BASELINE, env, client, max_tokens=0)
    assert result.stop_reason == 'BUDGET_TOKENS_EXHAUSTED'
    assert result.counters.model_calls == 0 and not client.calls

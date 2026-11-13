"""Configured run limits stop dispatch and preserve a versioned reviewable partial result."""
from contextlib import closing
from pathlib import Path

import pytest
from pydantic import TypeAdapter
from adjudicator.contracts.schemas import ClaimInput, PolicyChunk
from adjudicator.ingestion.intake import load_case, submit_claim
from adjudicator.llm.client import FakeModelClient
from adjudicator.storage.db import connect
from adjudicator.storage.ledger import load_result, list_evidence
from adjudicator.workflows import investigation

FIX=Path(__file__).parent/'fixtures'


@pytest.fixture
def env(tmp_path):
    conn=connect(tmp_path/'run.sqlite3')
    claim=ClaimInput.model_validate_json((FIX/'contracts/ClaimInput__structured_ready.json').read_text())
    case=submit_claim(conn,tmp_path/'uploads',claim)
    chunks=TypeAdapter(list[PolicyChunk]).validate_json((FIX/'policy_chunks_synthetic.json').read_text())
    yield conn,case,chunks,tmp_path/'run.sqlite3'
    conn.close()


def run(env,**changes):
    conn,case,chunks,_=env
    kwargs=dict(case_id=case.case_id,run_id='budget-run',expected_case_version=case.version,
        chunks=chunks,client_factory=lambda:FakeModelClient([]))
    return investigation.investigate_case(conn,**{**kwargs,**changes})


def test_impossible_preparation_limit_fails_before_work(env,monkeypatch):
    monkeypatch.setattr(investigation,'_packet',lambda *a,**k:pytest.fail('preparation must not run'))
    with pytest.raises(ValueError,match='preparation'):
        run(env,max_tool_attempts=1)
    assert load_case(env[0],env[1].case_id)==env[1]


def test_core_tool_denied_preserves_preparation_and_review_after_restart(env,monkeypatch):
    from adjudicator.workflows import engine
    monkeypatch.setattr(engine,'fetch_wind',lambda *a,**k:pytest.fail('weather budget denied'))
    client=FakeModelClient([])
    result=run(env,workflow_mode='FIXED_SEQUENCE_CONTROL',max_tool_attempts=2,client_factory=lambda:client)
    assert result.stop_reason=='BUDGET_TOOLS_EXHAUSTED' and result.counters.tool_attempts==2
    assert result.counters.model_calls==0 and result.triage_outcome=='NEEDS_INFORMATION'
    assert not client.calls and result.unresolved_issues
    with closing(connect(env[3])) as restarted:
        case=load_case(restarted,result.case_id)
        assert case.execution_state=='AWAITING_REVIEW' and case.counters==result.counters
        assert load_result(restarted,case_id=case.case_id,run_id=case.run_id)==result
        assert list_evidence(restarted,case_id=case.case_id,run_id=case.run_id)


def test_preparation_elapsed_time_consumes_same_run_clock(env,monkeypatch):
    now=[100.0]
    monkeypatch.setattr(investigation.time,'monotonic',lambda:now[0])
    original=investigation._packet
    def slow(*args,**kwargs):
        packet=original(*args,**kwargs);now[0]+=2;return packet
    monkeypatch.setattr(investigation,'_packet',slow)
    client=FakeModelClient([])
    result=run(env,max_active_seconds=1,client_factory=lambda:client)
    assert result.stop_reason=='BUDGET_TIME_EXHAUSTED'
    assert result.counters.tool_attempts==2 and result.counters.model_calls==0
    assert result.counters.active_ms>=2000 and not client.calls
    assert load_case(env[0],result.case_id).execution_state=='AWAITING_REVIEW'


def test_counter_checkpoint_is_visible_before_external_call_without_version_bump(env):
    class Observe(FakeModelClient):
        def complete(self,*args,**kwargs):
            case=load_case(env[0],env[1].case_id)
            assert case.execution_state=='INVESTIGATING' and case.version==env[1].version+1
            assert case.counters.tool_attempts==2 and case.counters.model_calls==1
            assert case.counters.tokens_reserved>0
            return super().complete(*args,**kwargs)
    from adjudicator.llm.client import ModelReply
    client=Observe([ModelReply(ok=True,model_id='fake',content='{"proposed_outcome":"READY_FOR_REVIEW","findings":[],"unresolved_issues":[]}',usage={'total_tokens':50})])
    result=run(env,client_factory=lambda:client)
    assert result.counters.tokens_used==50

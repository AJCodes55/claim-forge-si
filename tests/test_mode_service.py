"""Mode selection reaches the shared service, persistence, review and masked export."""
import json
from contextlib import closing
from pathlib import Path

import pytest
from adjudicator import cli
from adjudicator.contracts.enums import WorkflowMode
from adjudicator.contracts.schemas import ToolResult, utcnow
from adjudicator.settings import Settings
from adjudicator.storage.db import connect
from adjudicator.storage.decisions import list_decisions
from adjudicator.ingestion.intake import load_case
from adjudicator.storage.ledger import load_packet, load_result

ROOT = Path(__file__).parents[1]


@pytest.mark.parametrize('mode', list(WorkflowMode))
def test_cli_mode_uses_common_review_and_exports_decision_trace(monkeypatch,tmp_path,capsys,mode):
    from adjudicator.workflows import engine
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli,'Settings',lambda:Settings(_env_file=None,app_profile='test',
        policy_manifest_path=ROOT/'configs/policy_manifest.json'))
    calls=[]
    def weather(lat,lon,time,tz,**kwargs):
        calls.append((lat,lon,time,tz,kwargs))
        return ToolResult(tool_name='weather',attempt_id='weather-mode-test',status='NO_DATA',
            error='Synthetic missing weather',started_at=utcnow(),completed_at=utcnow(),latency_ms=0)
    monkeypatch.setattr(engine,'fetch_wind',weather)
    assert cli.main(['investigate',str(ROOT/'tests/fixtures/contracts/ClaimInput__structured_ready.json'),
        '--mode',mode.value,'--weather-mode','REPLAYED','--fake-model'])==0
    result=json.loads(capsys.readouterr().out)
    assert result['workflow_mode']==mode.value and len(calls)==(mode!=WorkflowMode.ONE_PASS_BASELINE)
    with closing(connect(tmp_path/'var/adjudicator.sqlite3')) as conn:
        scope=dict(case_id=result['case_id'],run_id=result['run_id'])
        case=load_case(conn,result['case_id'])
        assert case.execution_state=='AWAITING_REVIEW' and case.workflow_mode==mode
        assert load_packet(conn,**scope).packet_hash==result['packet_hash']
        assert load_result(conn,**scope).case_version==case.version-1
        decisions=list_decisions(conn,**scope)
        assert bool(decisions)==(mode==WorkflowMode.DYNAMIC_ADAPTIVE_WORKFLOW)
        assert case.plan==[f'{d.action}: {d.gap}' for d in decisions]
    assert cli.main(['export-evidence','--case-id',result['case_id'],'--run-id',result['run_id']])==0
    shared=capsys.readouterr().out
    assert result['case_id'] not in shared
    assert len(json.loads(shared)['decisions'])==len(decisions)


def test_all_modes_consume_one_identical_sealed_packet_in_isolated_runs(monkeypatch):
    from pydantic import TypeAdapter
    from adjudicator.contracts.schemas import ClaimInput, PolicyChunk, PolicyQuestionResult
    from adjudicator.llm.client import FakeModelClient, ModelReply
    from adjudicator.storage.checks import initialize_checks
    from adjudicator.storage.ledger import create_run
    from adjudicator.workflows.baseline import build_packet, run_mode
    from adjudicator.workflows import engine
    claim=ClaimInput.model_validate_json((ROOT/'tests/fixtures/contracts/ClaimInput__structured_ready.json').read_text())
    chunks=TypeAdapter(list[PolicyChunk]).validate_json((ROOT/'tests/fixtures/policy_chunks_synthetic.json').read_text())
    questions=[PolicyQuestionResult(check_name=name,query='synthetic',chunk_ids=[chunks[0].chunk_id],excerpts=[chunks[0]])
        for name in ('POLICY_COVERAGE','POLICY_EXCLUSIONS','POLICY_DEDUCTIBLE','POLICY_PERIOD')]
    packet=build_packet(claim,chunks,policy_provenance={'selections':[q.model_dump(mode='json') for q in questions]})
    original=packet.model_dump_json()
    monkeypatch.setattr(engine,'fetch_wind',lambda *a,**k:ToolResult(tool_name='weather',attempt_id='shared-weather',
        status='OK',evidence_id='ev_shared_weather',data={'max_wind_gust_10m':35},
        started_at=utcnow(),completed_at=utcnow(),latency_ms=0))
    with closing(connect(':memory:')) as conn:
        for mode in WorkflowMode:
            scope=dict(case_id='case-shared',run_id='shared-'+mode.value)
            create_run(conn,packet,workflow_mode=mode,**scope)
            initialize_checks(conn,**scope)
            client=FakeModelClient([ModelReply(ok=True,model_id='fake',content=cli.FAKE_REPLY)])
            result=run_mode(mode,packet,client,conn=conn,claim=claim,**scope)
            assert result.packet_hash==packet.packet_hash
            assert result.counters.tool_attempts==(2 if mode==WorkflowMode.ONE_PASS_BASELINE else 3)
            assert result.counters.model_calls==1 and packet.model_dump_json()==original

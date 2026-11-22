"""Code-only traces: scope, confidentiality, atomicity and operational truth."""
import json
from pathlib import Path

import pytest

from adjudicator.contracts.schemas import SharedTraceExport, ReviewAction, utcnow
from adjudicator.ingestion.errors import Conflict
from adjudicator.ingestion.intake import load_case
from adjudicator.storage.db import connect, transaction
from adjudicator.storage.traces import export_trace, append_trace
from adjudicator.workflows.investigation import review_case, cancel_case
from adjudicator.workflows.resume import resume_case
from test_resume import initial, queue, request, model


@pytest.mark.parametrize('mode',['ONE_PASS_BASELINE','FIXED_SEQUENCE_CONTROL','DYNAMIC_ADAPTIVE_WORKFLOW'])
def test_normal_trace_links_calls_checks_versions_and_final_state(tmp_path,monkeypatch,mode):
    conn,claim,result=initial(tmp_path,monkeypatch,mode=mode)
    trace=export_trace(conn,case_id=claim.case_id,run_id=result.run_id)
    SharedTraceExport.model_validate(trace)
    assert trace['coverage']=='NATIVE' and trace['status']=='REVIEW'
    events=trace['events']; assert events[0]['kind']=='RUN_STARTED'
    assert events[-1]['kind']=='REVIEW_READY' and events[-1]['state_to']=='AWAITING_REVIEW'
    assert trace['stop_reason']==result.stop_reason
    assert [e['sequence'] for e in events]==list(range(1,len(events)+1))
    dispatches=[e for e in events if e['kind']=='CALL_DISPATCHED']
    model_calls=[e for e in dispatches if e['operation']=='model_completion']
    assert len(model_calls)==result.counters.model_calls
    assert all(e['prompt_version']=='baseline-v11-exclusion-clause-guide' for e in model_calls)
    assert len([e for e in events if e['kind']=='CHECK_SNAPSHOT'])==6
    assert len([e for e in events if e['kind']=='PREPARATION_COMPLETED'])==2
    assert all(e['duration_ms'] is None for e in events if e['kind']=='PREPARATION_COMPLETED')
    assert trace['counters']==result.counters.model_dump(mode='json')
    assert trace['cost_usd'] is None and trace['pricing_status']=='UNKNOWN'
    conn.close()


def test_human_review_resume_and_replay_preserve_history_without_duplicate_events(tmp_path,monkeypatch):
    conn,claim,parent=initial(tmp_path,monkeypatch)
    waiting,action=queue(conn,claim.case_id)
    before=export_trace(conn,case_id=claim.case_id,run_id=parent.run_id)
    assert before['events'][-1]['kind']=='HUMAN_REVIEW'
    assert before['events'][-1]['review_decision']=='REQUEST_MORE_EVIDENCE'
    review_case(conn,action)
    assert export_trace(conn,case_id=claim.case_id,run_id=parent.run_id)==before
    req=request(waiting,action);child=resume_case(conn,req,client_factory=model)
    trace=export_trace(conn,case_id=claim.case_id,run_id=child.run_id)
    assert trace['parent_run_ref']==before['run_ref']
    assert trace['inherited_calls']==parent.counters.tool_attempts+parent.counters.model_calls
    assert trace['run_local_counters']['model_calls']==1 and trace['run_local_counters']['tool_attempts']==0
    assert trace['events'][0]['parent_run_ref']==before['run_ref']
    assert not any(e['kind']=='PREPARATION_COMPLETED' for e in trace['events'])
    assert len([e for e in trace['events'] if e['kind']=='CALL_DISPATCHED'])==1
    resume_case(conn,req,client_factory=lambda:pytest.fail('replay'))
    assert export_trace(conn,case_id=claim.case_id,run_id=child.run_id)==trace
    conn.close();conn=connect(tmp_path/'resume.sqlite3')
    assert export_trace(conn,case_id=claim.case_id,run_id=child.run_id)==trace
    conn.close()


@pytest.mark.parametrize('decision',['ACCEPT_RECOMMENDATION','OVERRIDE_OUTCOME'])
def test_review_trace_omits_identity_reason_and_free_text(tmp_path,monkeypatch,decision):
    conn,claim,result=initial(tmp_path,monkeypatch)
    case=load_case(conn,claim.case_id)
    action=ReviewAction(case_id=claim.case_id,run_id=result.run_id,action_id='Lena-Ortiz-5551234567',
        expected_case_version=case.version,reviewer_id='lena@example.invalid',decision=decision,
        final_outcome='NEEDS_INFORMATION' if decision=='OVERRIDE_OUTCOME' else None,
        reason='Name: Lena Ortiz. secret-canary-value-12345',submitted_at=utcnow())
    review_case(conn,action)
    trace=export_trace(conn,case_id=claim.case_id,run_id=result.run_id)
    raw=json.dumps(trace)
    for value in (action.action_id,action.reviewer_id,'Lena Ortiz','secret-canary-value-12345',claim.case_id,result.run_id):
        assert value not in raw
    assert trace['events'][-1]['state_to']=='COMPLETED'
    conn.close()


def test_followup_text_and_new_pii_never_enter_even_private_event_payload(tmp_path,monkeypatch):
    conn,claim,_=initial(tmp_path,monkeypatch)
    waiting,action=queue(conn,claim.case_id)
    note='Name: Lena Ortiz. Email lena@example.invalid. Synthetic secret-canary-value-12345.'
    child=resume_case(conn,request(waiting,action,note=note),client_factory=model)
    payloads=''.join(r[0] for r in conn.execute('SELECT event_json FROM run_traces'))
    shared=json.dumps(export_trace(conn,case_id=claim.case_id,run_id=child.run_id))
    for value in ('Lena Ortiz','lena@example.invalid','secret-canary-value-12345',action.followup_question,claim.narrative):
        assert value not in payloads and value not in shared
    for key in ('request_hash','source_input_hash','response','owner','key','prompt','content'):
        assert '"'+key+'":' not in payloads
    conn.close()


@pytest.mark.parametrize('corruption',['payload','sequence','delete_first','delete_last','delete_all','head','scope','binary_digest','binary_previous','binary_payload'])
def test_corrupt_event_history_fails_closed(tmp_path,monkeypatch,corruption):
    conn,claim,result=initial(tmp_path,monkeypatch)
    if corruption=='payload':conn.execute("UPDATE run_traces SET event_json=replace(event_json,'RUN_STARTED','FAILED') WHERE sequence=1")
    elif corruption=='sequence':conn.execute('UPDATE run_traces SET sequence=1000 WHERE sequence=1')
    elif corruption=='delete_first':conn.execute('DELETE FROM run_traces WHERE sequence=1')
    elif corruption=='delete_last':conn.execute('DELETE FROM run_traces WHERE sequence=(SELECT max(sequence) FROM run_traces)')
    elif corruption=='delete_all':conn.execute('DELETE FROM run_traces')
    elif corruption=='head':conn.execute("UPDATE run_trace_heads SET digest='bad'")
    elif corruption=='binary_digest':conn.execute("UPDATE run_traces SET digest=x'00' WHERE sequence=1")
    elif corruption=='binary_previous':conn.execute("UPDATE run_traces SET previous_digest=x'00' WHERE sequence=1")
    elif corruption=='binary_payload':conn.execute("UPDATE run_traces SET event_json=x'00' WHERE sequence=1")
    else:
        conn.execute("UPDATE run_traces SET event_json=replace(event_json,'case_','case_a') WHERE sequence=1")
    with pytest.raises(Conflict):export_trace(conn,case_id=claim.case_id,run_id=result.run_id)
    conn.close()


def test_export_is_read_only_and_does_not_commit_callers_transaction(tmp_path,monkeypatch):
    conn,claim,result=initial(tmp_path,monkeypatch)
    with transaction(conn):
        conn.execute("INSERT INTO actions VALUES ('test-case','test-action','test-hash','{}')")
        trace=export_trace(conn,case_id=claim.case_id,run_id=result.run_id)
        assert conn.in_transaction and trace['events']
    assert not conn.in_transaction
    with pytest.raises(Conflict):export_trace(conn,case_id='foreign-case',run_id=result.run_id)
    conn.close()


def test_trace_failure_rolls_back_execution_claim_and_never_dispatches(tmp_path,monkeypatch):
    import sqlite3
    from adjudicator.contracts.schemas import ClaimInput
    from adjudicator.ingestion.intake import submit_claim
    from adjudicator.workflows.investigation import investigate_case
    from adjudicator.contracts.schemas import PolicyChunk
    from pydantic import TypeAdapter
    conn=connect(tmp_path/'trace.sqlite3')
    fixtures=Path(__file__).parent/'fixtures'
    claim=ClaimInput.model_validate_json((fixtures/'contracts/ClaimInput__structured_ready.json').read_text())
    chunks=TypeAdapter(list[PolicyChunk]).validate_json((fixtures/'policy_chunks_synthetic.json').read_text())
    case=submit_claim(conn,tmp_path/'uploads',claim)
    conn.execute("CREATE TRIGGER trace_fail BEFORE INSERT ON run_traces BEGIN SELECT RAISE(ABORT,'synthetic trace failure'); END")
    with pytest.raises(sqlite3.IntegrityError):
        investigate_case(conn,case_id=claim.case_id,run_id='run-trace-fail',expected_case_version=case.version,
            chunks=chunks,client_factory=lambda:pytest.fail('uncommitted dispatch'))
    assert load_case(conn,claim.case_id)==case
    assert conn.execute('SELECT COUNT(*) FROM evidence_runs').fetchone()[0]==0
    assert conn.execute('SELECT COUNT(*) FROM run_trace_heads').fetchone()[0]==0
    conn.close()


def test_trace_schema_rejects_arbitrary_text_instead_of_masking_it(tmp_path,monkeypatch):
    from pydantic import ValidationError
    conn,claim,result=initial(tmp_path,monkeypatch)
    before=export_trace(conn,case_id=claim.case_id,run_id=result.run_id)
    with pytest.raises(ValidationError),transaction(conn):
        append_trace(conn,claim.case_id,result.run_id,'CHECKPOINT',1.0,prompt='secret-canary')
    assert export_trace(conn,case_id=claim.case_id,run_id=result.run_id)==before
    conn.close()


@pytest.mark.parametrize('site',['before_model','after_model','inside_tool_commit','after_tool_commit'])
def test_real_process_exit_recovery_keeps_atomic_trace_and_never_invents_a_call(tmp_path,site):
    from test_recovery import crash,recover,RUN
    conn,_,case_id=crash(tmp_path,site)
    before=export_trace(conn,case_id=case_id,run_id=RUN)
    assert before['status']=='ACTIVE'
    before_dispatches=len([e for e in before['events'] if e['kind']=='CALL_DISPATCHED'])
    if site=='inside_tool_commit':
        assert not any(e['kind']=='CHECK_RECORDED' and e['check_name']=='WEATHER' for e in before['events'])
    original_version=load_case(conn,case_id).version
    result=recover(conn,case_id,version=original_version)
    after=export_trace(conn,case_id=case_id,run_id=RUN)
    assert after['status']=='REVIEW' and after['events'][-1]['kind']=='REVIEW_READY'
    assert any(e['kind']=='RECOVERED' for e in after['events'])
    assert len([e for e in after['events'] if e['kind']=='CALL_DISPATCHED'])==before_dispatches
    assert after['counters']==result.counters.model_dump(mode='json')
    assert all(e['duration_ms'] is None for e in after['events'] if e['kind']=='CALL_UNKNOWN')
    assert after['events'][:len(before['events'])]==before['events']
    recover(conn,case_id,version=original_version)
    assert export_trace(conn,case_id=case_id,run_id=RUN)==after
    conn.close()


def test_cancelled_pending_call_is_unknown_and_traced_once(tmp_path):
    from test_recovery import crash,RUN
    conn,_,case_id=crash(tmp_path,'during_model')
    case=load_case(conn,case_id)
    cancel_case(conn,case_id=case_id,expected_case_version=case.version)
    trace=export_trace(conn,case_id=case_id,run_id=RUN)
    assert trace['status']=='CANCELLED' and trace['unknown_usage']
    assert trace['counters']['tokens_used'] is None and trace['stop_reason']=='USER_CANCELLED'
    assert trace['events'][-1]['kind']=='CANCELLED'
    assert len([e for e in trace['events'] if e['kind']=='CALL_UNKNOWN'])==1
    cancel_case(conn,case_id=case_id,expected_case_version=case.version)
    assert export_trace(conn,case_id=case_id,run_id=RUN)==trace
    conn.close()


def test_missing_usage_and_hostile_model_metadata_are_not_fabricated_or_echoed(tmp_path,monkeypatch):
    from adjudicator.workflows import investigation
    original=investigation.run_mode
    def wrapped(mode,packet,client,**kwargs):
        for reply in client.replies: reply.model_id='sk-synthetic-secret-canary-Lena-Ortiz';reply.usage=None
        return original(mode,packet,client,**kwargs)
    monkeypatch.setattr(investigation,'run_mode',wrapped)
    conn,claim,result=initial(tmp_path,monkeypatch)
    trace=export_trace(conn,case_id=claim.case_id,run_id=result.run_id)
    assert trace['unknown_usage'] and trace['counters']['tokens_used'] is None
    event=next(e for e in trace['events'] if e['kind']=='CALL_COMPLETED' and e['operation']=='model_completion')
    assert event['model']=='OTHER' and event['tokens_used'] is None and not event['usage_known']
    assert 'sk-synthetic-secret-canary-Lena-Ortiz' not in json.dumps(trace)
    assert 'sk-synthetic-secret-canary-Lena-Ortiz' not in ''.join(r[0] for r in conn.execute('SELECT event_json FROM run_traces'))
    conn.close()


def test_legacy_migration_adds_trace_tables_without_fabricating_history(tmp_path,monkeypatch):
    conn,claim,result=initial(tmp_path,monkeypatch)
    saved=conn.execute('SELECT result_json FROM evidence_runs').fetchone()[0]
    # A real pre-trace execution has no native marker. Deleting a native
    # history is corruption, not a legitimate legacy migration fixture.
    from adjudicator.storage.execution import load_execution,write_record
    old=load_execution(conn,case_id=claim.case_id,run_id=result.run_id)
    write_record(conn,old.model_copy(update={'trace_version':None}))
    conn.execute('DROP TABLE run_trace_heads');conn.execute('DROP TABLE run_traces')
    conn.execute('PRAGMA user_version=2');conn.close()
    conn=connect(tmp_path/'resume.sqlite3')
    assert conn.execute('PRAGMA user_version').fetchone()[0]==4
    trace=export_trace(conn,case_id=claim.case_id,run_id=result.run_id)
    assert trace['coverage']=='PARTIAL_LEGACY' and trace['events']==[]
    assert conn.execute('SELECT result_json FROM evidence_runs').fetchone()[0]==saved
    assert trace['counters']==result.counters.model_dump(mode='json')
    conn.close()


def test_event_bound_never_silently_truncates_history(tmp_path,monkeypatch):
    from adjudicator.storage import traces
    conn,claim,result=initial(tmp_path,monkeypatch)
    monkeypatch.setattr(traces,'MAX_EVENTS',1)
    with pytest.raises(Conflict,match='allowance'):export_trace(conn,case_id=claim.case_id,run_id=result.run_id)
    before=load_case(conn,claim.case_id)
    with pytest.raises(Conflict,match='allowance'):queue(conn,claim.case_id)
    assert load_case(conn,claim.case_id)==before
    assert not conn.execute('SELECT * FROM continuation_requests').fetchall()
    conn.close()


def test_cli_exports_trace_without_private_fields(tmp_path,monkeypatch,capsys):
    from adjudicator import cli
    from adjudicator.settings import Settings
    conn,claim,result=initial(tmp_path,monkeypatch)
    monkeypatch.setattr(cli,'Settings',lambda:Settings(_env_file=None,app_profile='test',sqlite_path=tmp_path/'resume.sqlite3'))
    assert cli.main(['export-trace','--case-id',claim.case_id,'--run-id',result.run_id])==0
    value=json.loads(capsys.readouterr().out)
    assert value==export_trace(conn,case_id=claim.case_id,run_id=result.run_id)
    assert 'owner' not in value and 'source_input_hash' not in value
    assert cli.main(['export-trace','--case-id','other-case','--run-id',result.run_id])==2
    conn.close()


def test_actual_semantic_calls_and_support_audits_have_separate_trace_events(tmp_path,monkeypatch):
    from test_policy_rules import run,full_findings,recommendation,judgment,ROOT
    from adjudicator.retrieval.policy import load_policy
    index=load_policy(ROOT/'configs/policy_manifest.json')
    result,client,_,conn=run(tmp_path,monkeypatch,index,[recommendation(*full_findings(index)),judgment(),judgment()])
    trace=export_trace(conn,case_id=result.case_id,run_id=result.run_id)
    dispatches=[e for e in trace['events'] if e['kind']=='CALL_DISPATCHED' and e['operation']=='model_completion']
    assert len(dispatches)==3
    verifier_version='policy-support-v10-clause-specific-no-exclusion'
    assert [e['prompt_version'] for e in dispatches]==['baseline-v11-exclusion-clause-guide',verifier_version,verifier_version]
    assert [e['prompt_version'] for e in trace['events'] if e['kind']=='SUPPORT_ASSESSED']==[verifier_version,verifier_version]
    assert trace['counters']['tokens_used']==300 and trace['run_local_counters']['model_calls']==3
    assert trace['stop_reason']==result.stop_reason
    conn.close()


def test_closed_worker_cannot_write_a_check_trace(tmp_path,monkeypatch):
    from adjudicator.storage.traces import managed_trace
    conn,claim,result=initial(tmp_path,monkeypatch)
    before=export_trace(conn,case_id=claim.case_id,run_id=result.run_id)
    with pytest.raises(Conflict),transaction(conn):
        managed_trace(conn,claim.case_id,result.run_id,'CHECK_RECORDED',check_name='WEATHER',check_status='SATISFIED')
    assert export_trace(conn,case_id=claim.case_id,run_id=result.run_id)==before
    conn.close()


def test_export_during_blocked_child_sees_a_consistent_committed_prefix(tmp_path,monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from adjudicator.llm.client import FakeModelClient
    conn,claim,_=initial(tmp_path,monkeypatch)
    waiting,action=queue(conn,claim.case_id);req=request(waiting,action)
    entered,release=Event(),Event()
    class Blocking(FakeModelClient):
        def complete(self,*args,**kwargs):
            entered.set();assert release.wait(10)
            return super().complete(*args,**kwargs)
    def run():
        db=connect(tmp_path/'resume.sqlite3')
        try:return resume_case(db,req,client_factory=lambda:Blocking(model().replies))
        finally:db.close()
    with ThreadPoolExecutor(max_workers=1) as pool:
        future=pool.submit(run)
        try:
            assert entered.wait(10)
            child=load_case(conn,claim.case_id).run_id
            prefix=None
            for _ in range(5):
                observed=export_trace(conn,case_id=claim.case_id,run_id=child)
                assert observed['status']=='ACTIVE' and observed['pending_output_reservations']
                assert observed['events'][-1]['kind']=='CALL_DISPATCHED'
                if prefix is not None:assert observed==prefix
                prefix=observed
        finally:release.set()
        result=future.result(timeout=10)
    final=export_trace(conn,case_id=claim.case_id,run_id=result.run_id)
    assert final['events'][:len(prefix['events'])]==prefix['events']
    assert final['status']=='REVIEW' and final['pending_output_reservations']==[]
    conn.close()


@pytest.mark.parametrize('field',['model_calls','tool_attempts','tokens_used','tokens_reserved','active_ms'])
def test_trace_summary_rejects_mutated_budget_counters(tmp_path,monkeypatch,field):
    from adjudicator.storage.execution import load_execution,write_record
    conn,claim,result=initial(tmp_path,monkeypatch)
    record=load_execution(conn,case_id=claim.case_id,run_id=result.run_id)
    counters=record.budget.counters.model_copy(update={field:getattr(record.budget.counters,field)+1})
    write_record(conn,record.model_copy(update={'budget':record.budget.model_copy(update={'counters':counters})}))
    with pytest.raises(Conflict):export_trace(conn,case_id=claim.case_id,run_id=result.run_id)
    conn.close()

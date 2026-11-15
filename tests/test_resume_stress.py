"""Second review/resume stress pass: independently perturb persisted boundaries."""
import json
from datetime import timedelta

import pytest

from adjudicator.contracts.enums import WorkflowMode
from adjudicator.ingestion.errors import Conflict
from adjudicator.ingestion.intake import load_case, _save_state
from adjudicator.storage.db import transaction
from adjudicator.storage.execution import load_execution, write_record, list_calls, write_call
from adjudicator.storage.continuations import load_continuation
from adjudicator.workflows.resume import resume_case
from test_resume import initial, queue, request, model


@pytest.mark.parametrize('field', ['location','incident_time','narrative','incident_timezone'])
def test_authoritative_claim_drift_after_approval_rejects_before_child(tmp_path, monkeypatch, field):
    conn, claim, _ = initial(tmp_path, monkeypatch)
    waiting, action = queue(conn, claim.case_id, checks=['WEATHER'])
    data = json.loads(claim.model_dump_json())
    if field == 'location': data['location']['latitude'] = 30.0
    elif field == 'incident_time': data['incident_time'] = (claim.incident_time+timedelta(hours=1)).isoformat()
    elif field == 'narrative': data['narrative'] = 'Synthetic unrelated cause of damage.'
    else: data['incident_timezone'] = 'America/Winnipeg'
    conn.execute('UPDATE cases SET claim_json=? WHERE case_id=?',(json.dumps(data),claim.case_id))
    with pytest.raises(Conflict):
        resume_case(conn, request(waiting, action),client_factory=model)
    assert load_case(conn, claim.case_id) == waiting
    assert conn.execute('SELECT COUNT(*) FROM evidence_runs').fetchone()[0] == 1
    conn.close()


def test_approval_cannot_reset_counters_when_case_and_execution_disagree_with_result(tmp_path, monkeypatch):
    conn, claim, _ = initial(tmp_path, monkeypatch)
    case = load_case(conn, claim.case_id)
    record = load_execution(conn, case_id=claim.case_id, run_id=case.run_id)
    counters = case.counters.model_copy(update={'tokens_used':0})
    with transaction(conn):
        _save_state(conn,case.model_copy(update={'counters':counters}),case.version)
        write_record(conn,record.model_copy(update={'budget':record.budget.model_copy(update={'counters':counters})}))
    with pytest.raises(Conflict): queue(conn,claim.case_id)
    conn.close()


def test_approval_rejects_usage_receipt_disagreement(tmp_path, monkeypatch):
    conn, claim, _ = initial(tmp_path, monkeypatch)
    case = load_case(conn, claim.case_id)
    call = next(c for c in list_calls(conn,case_id=claim.case_id,run_id=case.run_id) if c.kind=='MODEL')
    write_call(conn,call.model_copy(update={'response':{**call.response,'total_tokens':99}}))
    with pytest.raises(Conflict): queue(conn,claim.case_id)
    conn.close()


def test_resume_cannot_silently_change_workflow_mode(tmp_path, monkeypatch):
    conn, claim, _ = initial(tmp_path, monkeypatch)
    waiting, action = queue(conn,claim.case_id)
    _save_state(conn,waiting.model_copy(update={'workflow_mode':WorkflowMode.FIXED_SEQUENCE_CONTROL}),waiting.version)
    with pytest.raises(Conflict): resume_case(conn,request(waiting,action),client_factory=model)
    conn.close()


@pytest.mark.parametrize('corrupt', ['[]','null','{"operation":"RESUME"}', 'broken-json'])
def test_corrupt_resume_receipt_returns_controlled_conflict(tmp_path, monkeypatch, corrupt):
    conn, claim, _ = initial(tmp_path, monkeypatch)
    waiting, action = queue(conn,claim.case_id); req=request(waiting,action)
    resume_case(conn,req,client_factory=model)
    before=load_case(conn,claim.case_id)
    conn.execute('UPDATE actions SET response_json=? WHERE case_id=? AND action_id=?',(corrupt,claim.case_id,req.action_id))
    with pytest.raises(Conflict): resume_case(conn,req,client_factory=lambda:pytest.fail('corrupt replay dispatch'))
    assert load_case(conn,claim.case_id)==before
    conn.close()


def test_resume_claim_transaction_rolls_back_all_child_state_on_receipt_failure(tmp_path, monkeypatch):
    import sqlite3
    conn, claim, _ = initial(tmp_path, monkeypatch)
    waiting, action = queue(conn,claim.case_id); req=request(waiting,action)
    conn.execute("CREATE TRIGGER fail_resume BEFORE INSERT ON actions WHEN NEW.action_id='resume-action-001' BEGIN SELECT RAISE(ABORT,'synthetic failure'); END")
    with pytest.raises(sqlite3.IntegrityError): resume_case(conn,req,client_factory=lambda:pytest.fail('uncommitted child dispatched'))
    assert load_case(conn,claim.case_id)==waiting
    assert load_continuation(conn,case_id=claim.case_id,review_action_id=action.action_id).status=='QUEUED'
    assert conn.execute('SELECT COUNT(*) FROM evidence_runs').fetchone()[0]==1
    conn.execute('DROP TRIGGER fail_resume')
    result=resume_case(conn,req,client_factory=model)
    assert result.counters.model_calls==2
    conn.close()


def test_final_queue_write_failure_recovers_saved_candidate_without_repeating_call(tmp_path, monkeypatch):
    import sqlite3
    from adjudicator.workflows.recovery import recover_case
    conn, claim, _ = initial(tmp_path, monkeypatch)
    waiting, action = queue(conn,claim.case_id); req=request(waiting,action)
    conn.execute("CREATE TRIGGER fail_done BEFORE UPDATE ON continuation_requests WHEN json_extract(NEW.record_json,'$.status')='DONE' BEGIN SELECT RAISE(ABORT,'synthetic failure'); END")
    client=model()
    with pytest.raises(sqlite3.IntegrityError): resume_case(conn,req,client_factory=lambda:client)
    case=load_case(conn,claim.case_id)
    assert case.execution_state=='FAILED'
    child=load_execution(conn,case_id=claim.case_id,run_id=case.run_id)
    assert child.validated_result is not None
    assert load_continuation(conn,case_id=claim.case_id,review_action_id=action.action_id).status=='RUNNING'
    conn.execute('DROP TRIGGER fail_done')
    result=recover_case(conn,case_id=claim.case_id,run_id=case.run_id,expected_case_version=case.version,
        recovery_id='recover-final-transaction',lease_clock=lambda:child.expires_at+1)
    assert load_continuation(conn,case_id=claim.case_id,review_action_id=action.action_id).status=='DONE'
    assert resume_case(conn,req,client_factory=lambda:pytest.fail('candidate replay'))==result
    assert result.counters.model_calls==2 and len(client.calls)==1
    conn.close()


@pytest.mark.parametrize('repeat',range(5))
def test_cancel_recovery_race_on_interrupted_child_preserves_one_terminal_state(tmp_path, monkeypatch,repeat):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from adjudicator.storage.db import connect
    from adjudicator.workflows.investigation import cancel_case
    from adjudicator.workflows.recovery import recover_case
    conn, claim, _ = initial(tmp_path, monkeypatch)
    waiting, action = queue(conn,claim.case_id); req=request(waiting,action)
    class ProcessExit(BaseException): pass
    class Interrupted:
        def complete(self,*args,**kwargs): raise ProcessExit()
    with pytest.raises(ProcessExit): resume_case(conn,req,client_factory=Interrupted)
    case=load_case(conn,claim.case_id); record=load_execution(conn,case_id=claim.case_id,run_id=case.run_id)
    barrier=Barrier(2)
    def run(kind):
        db=connect(tmp_path/'resume.sqlite3')
        try:
            barrier.wait(timeout=10)
            try:
                if kind=='cancel': return cancel_case(db,case_id=claim.case_id,expected_case_version=case.version)
                return recover_case(db,case_id=claim.case_id,run_id=case.run_id,expected_case_version=case.version,
                    recovery_id='recover-child-race',lease_clock=lambda:record.expires_at+1)
            except Conflict: return None
        finally: db.close()
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes=list(pool.map(run,['cancel','recover']))
    assert sum(o is not None for o in outcomes)==1
    current=load_case(conn,claim.case_id)
    queue_state=load_continuation(conn,case_id=claim.case_id,review_action_id=action.action_id)
    assert (current.execution_state,queue_state.status) in [('CANCELLED','CANCELLED'),('AWAITING_REVIEW','DONE')]
    assert current.counters.tokens_used is None and current.counters.model_calls==2
    assert all(c.status!='PENDING' for c in list_calls(conn,case_id=claim.case_id,run_id=current.run_id))
    conn.close()


def test_human_wait_does_not_consume_original_active_budget(tmp_path, monkeypatch):
    from adjudicator.workflows import resume
    conn, claim, _ = initial(tmp_path, monkeypatch)
    waiting, action = queue(conn,claim.case_id)
    # A new monotonic origin represents a later process, not time spent working.
    monkeypatch.setattr(resume.time,'monotonic',lambda:1_000_000.0)
    result=resume_case(conn,request(waiting,action),client_factory=model)
    assert result.counters.active_ms==waiting.counters.active_ms
    conn.close()


def test_time_exhausted_during_child_setup_is_saved_without_dispatch(tmp_path, monkeypatch):
    from adjudicator.workflows import resume
    conn, claim, _ = initial(tmp_path, monkeypatch)
    waiting, action = queue(conn,claim.case_id)
    clock=[0.0]; monkeypatch.setattr(resume.time,'monotonic',lambda:clock[0])
    original=resume._clone_context
    def slow(*args,**kwargs):
        result=original(*args,**kwargs);clock[0]+=121;return result
    monkeypatch.setattr(resume,'_clone_context',slow)
    result=resume_case(conn,request(waiting,action),client_factory=lambda:pytest.fail('expired setup dispatched'))
    assert result.stop_reason=='BUDGET_TIME_EXHAUSTED'
    assert result.counters.model_calls==waiting.counters.model_calls
    assert result.counters.active_ms>=121000
    assert load_case(conn,claim.case_id).execution_state=='AWAITING_REVIEW'
    conn.close()


def test_legacy_input_binding_missing_requires_manual_handling(tmp_path, monkeypatch):
    conn, claim, _ = initial(tmp_path, monkeypatch)
    case=load_case(conn,claim.case_id)
    record=load_execution(conn,case_id=claim.case_id,run_id=case.run_id)
    write_record(conn,record.model_copy(update={'source_input_hash':None}))
    with pytest.raises(Conflict,match='binding'): queue(conn,claim.case_id)
    assert load_case(conn,claim.case_id)==case
    conn.close()


@pytest.mark.parametrize('response',[
    {'usage_known':False,'total_tokens':25},
    {'usage_known':True,'total_tokens':True},
    {'usage_known':True,'total_tokens':-1},
    {'usage_known':True,'total_tokens':'25'},
    None,
])
def test_invalid_completed_usage_receipts_cannot_authorize_more_work(tmp_path,monkeypatch,response):
    conn,claim,_=initial(tmp_path,monkeypatch)
    case=load_case(conn,claim.case_id)
    call=next(c for c in list_calls(conn,case_id=claim.case_id,run_id=case.run_id) if c.kind=='MODEL')
    write_call(conn,call.model_copy(update={'response':response}))
    with pytest.raises(Conflict): queue(conn,claim.case_id)
    assert load_case(conn,claim.case_id)==case
    conn.close()


def test_saved_input_digest_never_enters_shared_export(tmp_path,monkeypatch):
    from adjudicator.storage.exports import export_evidence
    conn,claim,_=initial(tmp_path,monkeypatch)
    waiting,action=queue(conn,claim.case_id)
    result=resume_case(conn,request(waiting,action),client_factory=model)
    record=load_execution(conn,case_id=claim.case_id,run_id=result.run_id)
    shared=json.dumps(export_evidence(conn,case_id=claim.case_id,run_id=result.run_id))
    assert record.source_input_hash and record.source_input_hash not in shared
    assert 'source_input_hash' not in shared
    conn.close()

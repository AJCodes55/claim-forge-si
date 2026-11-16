"""Independent second-pass corruption, native-history and accounting probes."""
import json

import pytest

from adjudicator.contracts.enums import StopReason
from adjudicator.ingestion.errors import Conflict
from adjudicator.storage.execution import load_execution,write_record
from adjudicator.storage.traces import export_trace
from adjudicator.ingestion.intake import load_case
from test_resume import initial,queue


def test_lost_native_events_and_head_cannot_be_relabelled_as_legacy(tmp_path,monkeypatch):
    conn,claim,result=initial(tmp_path,monkeypatch)
    conn.execute('DELETE FROM run_traces');conn.execute('DELETE FROM run_trace_heads')
    with pytest.raises(Conflict):export_trace(conn,case_id=claim.case_id,run_id=result.run_id)
    before=load_case(conn,claim.case_id)
    with pytest.raises(Conflict):queue(conn,claim.case_id)
    assert load_case(conn,claim.case_id)==before
    conn.close()


@pytest.mark.parametrize('change',['status','reason','limits'])
def test_trace_summary_cannot_contradict_signed_lifecycle_or_original_limits(tmp_path,monkeypatch,change):
    conn,claim,result=initial(tmp_path,monkeypatch)
    record=load_execution(conn,case_id=claim.case_id,run_id=result.run_id)
    if change=='status':record=record.model_copy(update={'status':'CANCELLED'})
    elif change=='reason':record=record.model_copy(update={'budget':record.budget.model_copy(update={'stop_reason':StopReason.USER_CANCELLED})})
    else:record=record.model_copy(update={'budget':record.budget.model_copy(update={'limits':record.budget.limits.model_copy(update={'max_tokens':999999})})})
    write_record(conn,record)
    with pytest.raises(Conflict):export_trace(conn,case_id=claim.case_id,run_id=result.run_id)
    conn.close()


def test_missing_pending_reservation_cannot_appear_as_a_valid_inflight_trace(tmp_path):
    from test_recovery import crash,RUN
    conn,_,case_id=crash(tmp_path,'before_model')
    record=load_execution(conn,case_id=case_id,run_id=RUN)
    assert record.budget.pending_outputs
    write_record(conn,record.model_copy(update={'budget':record.budget.model_copy(update={'pending_outputs':[]})}))
    with pytest.raises(Conflict):export_trace(conn,case_id=case_id,run_id=RUN)
    conn.close()


@pytest.mark.parametrize('change',['payload','digest','sequence'])
def test_bad_tail_cannot_be_extended_by_a_new_human_action(tmp_path,monkeypatch,change):
    conn,claim,result=initial(tmp_path,monkeypatch)
    if change=='payload':conn.execute("UPDATE run_traces SET event_json=replace(event_json,'REVIEW_READY','FAILED') WHERE sequence=(SELECT max(sequence) FROM run_traces)")
    elif change=='digest':
        conn.execute("UPDATE run_traces SET digest='bad' WHERE sequence=(SELECT max(sequence) FROM run_traces)")
        conn.execute("UPDATE run_trace_heads SET digest='bad'")
    else:
        conn.execute("UPDATE run_traces SET sequence='bad-sequence' WHERE sequence=(SELECT max(sequence) FROM run_traces)")
        conn.execute("UPDATE run_trace_heads SET sequence='bad-sequence'")
    before=load_case(conn,claim.case_id)
    with pytest.raises(Conflict):queue(conn,claim.case_id)
    assert load_case(conn,claim.case_id)==before
    conn.close()


def test_native_marker_loss_alone_cannot_disable_original_limit_checks(tmp_path,monkeypatch):
    conn,claim,result=initial(tmp_path,monkeypatch)
    record=load_execution(conn,case_id=claim.case_id,run_id=result.run_id)
    write_record(conn,record.model_copy(update={'trace_version':None}))
    with pytest.raises(Conflict):export_trace(conn,case_id=claim.case_id,run_id=result.run_id)
    before=load_case(conn,claim.case_id)
    with pytest.raises(Conflict):queue(conn,claim.case_id)
    assert load_case(conn,claim.case_id)==before
    conn.close()


def test_head_failure_after_model_reply_preserves_unknown_pending_usage_on_recovery(tmp_path,monkeypatch):
    import sqlite3
    from adjudicator.storage.continuations import load_continuation
    from adjudicator.workflows.resume import resume_case
    from adjudicator.workflows.recovery import recover_case
    from test_resume import request,model
    conn,claim,_=initial(tmp_path,monkeypatch)
    waiting,action=queue(conn,claim.case_id);req=request(waiting,action)
    conn.execute("""CREATE TRIGGER fail_completion_head BEFORE UPDATE ON run_trace_heads
      WHEN (SELECT json_extract(event_json,'$.kind') FROM run_traces
        WHERE case_id=NEW.case_id AND run_id=NEW.run_id ORDER BY sequence DESC LIMIT 1)='CALL_COMPLETED'
      BEGIN SELECT RAISE(ABORT,'synthetic head failure'); END""")
    client=model()
    with pytest.raises(sqlite3.IntegrityError):resume_case(conn,req,client_factory=lambda:client)
    case=load_case(conn,claim.case_id)
    assert case.execution_state=='FAILED' and len(client.calls)==1
    before=export_trace(conn,case_id=claim.case_id,run_id=case.run_id)
    assert before['events'][-1]['kind']=='FAILED'
    assert not any(e['kind']=='CALL_COMPLETED' for e in before['events'])
    assert before['pending_output_reservations']
    conn.execute('DROP TRIGGER fail_completion_head')
    record=load_execution(conn,case_id=claim.case_id,run_id=case.run_id)
    recovered=recover_case(conn,case_id=claim.case_id,run_id=case.run_id,expected_case_version=case.version,
        recovery_id='recover-trace-head',lease_clock=lambda:record.expires_at+1)
    after=export_trace(conn,case_id=claim.case_id,run_id=case.run_id)
    assert after['unknown_usage'] and after['counters']['tokens_used'] is None
    assert after['counters']['model_calls']==2 and after['status']=='REVIEW'
    assert after['events'][:len(before['events'])]==before['events']
    assert load_continuation(conn,case_id=claim.case_id,review_action_id=action.action_id).status=='DONE'
    assert resume_case(conn,req,client_factory=lambda:pytest.fail('recovered action replay'))==recovered
    conn.close()


def test_real_legacy_interruption_recovery_keeps_partial_coverage(tmp_path):
    from test_recovery import crash,recover,RUN
    conn,_,case_id=crash(tmp_path,'before_model')
    record=load_execution(conn,case_id=case_id,run_id=RUN)
    # Emulate pre-trace saved state, which genuinely lacked the native marker.
    write_record(conn,record.model_copy(update={'trace_version':None}))
    conn.execute('DELETE FROM run_traces');conn.execute('DELETE FROM run_trace_heads')
    recover(conn,case_id)
    trace=export_trace(conn,case_id=case_id,run_id=RUN)
    assert trace['coverage']=='PARTIAL_LEGACY' and trace['status']=='REVIEW'
    assert any(e['kind']=='RECOVERED' for e in trace['events'])
    assert not any(e['kind']=='RUN_STARTED' for e in trace['events'])
    conn.close()


@pytest.mark.parametrize('repeat',range(5))
def test_competing_human_actions_commit_exactly_one_review_event(tmp_path,monkeypatch,repeat):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from adjudicator.contracts.schemas import ReviewAction,utcnow
    from adjudicator.storage.db import connect
    from adjudicator.workflows.investigation import review_case
    conn,claim,result=initial(tmp_path,monkeypatch)
    before=export_trace(conn,case_id=claim.case_id,run_id=result.run_id)
    case=load_case(conn,claim.case_id);barrier=Barrier(2)
    def run(decision):
        db=connect(tmp_path/'resume.sqlite3')
        try:
            action=ReviewAction(case_id=claim.case_id,run_id=result.run_id,expected_case_version=case.version,
                action_id='race-'+decision,reviewer_id='synthetic-reviewer',decision=decision,submitted_at=utcnow(),
                followup_question='Synthetic follow-up?' if decision=='REQUEST_MORE_EVIDENCE' else None,
                followup_checks=[] if decision=='REQUEST_MORE_EVIDENCE' else None)
            barrier.wait(timeout=10)
            try:return review_case(db,action)
            except Conflict:return None
        finally:db.close()
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses=list(pool.map(run,['ACCEPT_RECOMMENDATION','REQUEST_MORE_EVIDENCE']))
    assert sum(value is not None for value in responses)==1
    after=export_trace(conn,case_id=claim.case_id,run_id=result.run_id)
    assert after['events'][:-1]==before['events']
    assert after['events'][-1]['kind']=='HUMAN_REVIEW'
    assert after['events'][-1]['review_decision']==load_case(conn,claim.case_id).review_history[-1].decision
    conn.close()


@pytest.mark.parametrize('change',['binary_payload','binary_digest','binary_previous','missing_first','changed_start'])
def test_additional_corrupt_boundaries_abort_human_action_atomically(tmp_path,monkeypatch,change):
    conn,claim,result=initial(tmp_path,monkeypatch)
    if change=='binary_payload':conn.execute("UPDATE run_traces SET event_json=x'00' WHERE sequence=(SELECT max(sequence) FROM run_traces)")
    elif change=='binary_digest':
        conn.execute("UPDATE run_traces SET digest=x'00' WHERE sequence=(SELECT max(sequence) FROM run_traces)")
        conn.execute("UPDATE run_trace_heads SET digest=x'00'")
    elif change=='binary_previous':conn.execute("UPDATE run_traces SET previous_digest=x'00' WHERE sequence=(SELECT max(sequence) FROM run_traces)")
    elif change=='missing_first':conn.execute('DELETE FROM run_traces WHERE sequence=1')
    else:conn.execute("UPDATE run_traces SET event_json=replace(event_json,'RUN_STARTED','FAILED') WHERE sequence=1")
    before=load_case(conn,claim.case_id)
    actions=conn.execute('SELECT COUNT(*) FROM actions').fetchone()[0]
    with pytest.raises(Conflict):queue(conn,claim.case_id)
    assert load_case(conn,claim.case_id)==before
    assert conn.execute('SELECT COUNT(*) FROM actions').fetchone()[0]==actions
    assert not conn.execute('SELECT * FROM continuation_requests').fetchall()
    conn.close()

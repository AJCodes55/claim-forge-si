"""HTTP acceptance storage can be verified independently of the HTTP framework."""
import pytest
from uuid import uuid4

from adjudicator.contracts.api import ApiJobConfig, StartInvestigationRequest
from adjudicator.contracts.schemas import ExecutionLimits,ClaimInput
from adjudicator.ingestion.errors import Conflict
from adjudicator.ingestion.intake import submit_claim
from adjudicator.storage.db import connect,transaction
from adjudicator.storage.api_jobs import (MIGRATION,investigation_run_id,insert_job,replay_job,claim_next,finish_job,load_job,cancel_jobs,QueueFull)
from pathlib import Path


def setup(tmp_path):
    conn=connect(tmp_path/'jobs.sqlite3');conn.executescript(MIGRATION)
    claim=ClaimInput.model_validate_json((Path(__file__).parent/'fixtures/contracts/ClaimInput__structured_ready.json').read_text())
    case=submit_claim(conn,tmp_path/'uploads',claim)
    request=StartInvestigationRequest(case_id=case.case_id,action_id='api-start-001',expected_case_version=case.version)
    config=ApiJobConfig(limits=ExecutionLimits(max_replans=2,max_tool_attempts=8,max_active_seconds=120,max_tokens=36000),weather_mode='REPLAYED',fingerprint='a'*64)
    return conn,request,config


def test_http_receipt_is_saved_and_changed_payload_cannot_replay(tmp_path):
    conn,request,config=setup(tmp_path)
    with transaction(conn):job=insert_job(conn,'INVESTIGATE',request,investigation_run_id(request),config)
    assert replay_job(conn,'INVESTIGATE',request)==job
    assert load_job(conn,job.job_id)==job and job.status=='QUEUED'
    with pytest.raises(Conflict):replay_job(conn,'INVESTIGATE',request.model_copy(update={'expected_case_version':99}))
    conn.close()


def test_single_case_claim_and_capacity_are_enforced_before_dispatch(tmp_path):
    conn,request,config=setup(tmp_path)
    with pytest.raises(QueueFull),transaction(conn):insert_job(conn,'INVESTIGATE',request,investigation_run_id(request),config,capacity=0)
    with transaction(conn):job=insert_job(conn,'INVESTIGATE',request,investigation_run_id(request),config)
    with pytest.raises(Conflict),transaction(conn):insert_job(conn,'INVESTIGATE',request.model_copy(update={'action_id':'api-start-002'}),'api-run-002',config)
    assert conn.execute('SELECT COUNT(*) FROM api_jobs').fetchone()[0]==1
    owner=uuid4().hex;claimed=claim_next(conn,owner)
    assert claimed.job_id==job.job_id and claimed.status=='RUNNING'
    assert claim_next(conn,owner) is None
    assert finish_job(conn,claimed,'SUCCEEDED')
    assert not finish_job(conn,claimed,'FAILED',failure_code='INTERNAL_ERROR')
    assert load_job(conn,job.job_id).status=='SUCCEEDED'
    conn.close()


def test_cancel_receipt_cannot_be_overwritten_by_late_worker(tmp_path):
    conn,request,config=setup(tmp_path)
    with transaction(conn):job=insert_job(conn,'INVESTIGATE',request,investigation_run_id(request),config)
    claimed=claim_next(conn,uuid4().hex)
    with transaction(conn):cancel_jobs(conn,request.case_id)
    assert not finish_job(conn,claimed,'SUCCEEDED')
    assert load_job(conn,job.job_id).status=='CANCELLED'
    conn.close()


def test_private_command_tampering_is_detected_without_echoing_input(tmp_path):
    conn,request,config=setup(tmp_path)
    with transaction(conn):job=insert_job(conn,'INVESTIGATE',request,investigation_run_id(request),config)
    encoded=job.model_dump_json().replace('api-start-001','api-start-bad')
    conn.execute('UPDATE api_jobs SET record_json=? WHERE job_id=?',(encoded,job.job_id))
    with pytest.raises(Conflict):load_job(conn,job.job_id)
    conn.close()

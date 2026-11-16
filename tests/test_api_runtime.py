"""Process ownership and worker restart behavior without HTTP dependencies."""
import time
from pathlib import Path
from uuid import uuid4

import pytest

from adjudicator.api.runtime import ProcessLock,JobRunner,configuration
from adjudicator.contracts.enums import WorkflowMode
from adjudicator.ingestion.errors import Conflict
from adjudicator.ingestion.intake import load_case
from adjudicator.storage.api_jobs import (investigation_run_id,insert_job,load_job,claim_next,reconcile_startup)
from adjudicator.storage.db import transaction
from adjudicator.settings import Settings
from adjudicator.retrieval.policy import load_policy
from test_api_jobs import setup
from test_resume import model


@pytest.fixture(scope='module')
def index():return load_policy(Path(__file__).parents[1]/'configs/policy_manifest.json')


def settings(tmp_path):
    return Settings(_env_file=None,app_profile='test',sqlite_path=tmp_path/'jobs.sqlite3',
        upload_root=tmp_path/'uploads',weather_mode='REPLAYED')


def test_native_lock_prevents_two_coordinators_and_releases_on_close(tmp_path):
    first=ProcessLock(tmp_path/'jobs.sqlite3');second=ProcessLock(tmp_path/'jobs.sqlite3')
    first.acquire()
    try:
        with pytest.raises(Conflict):second.acquire()
    finally:first.release()
    second.acquire();second.release()


def test_saved_queued_job_executes_once_in_background_and_closes_to_review(tmp_path,index):
    conn,req,_=setup(tmp_path);cfg=configuration(settings(tmp_path),index)
    req=req.model_copy(update={'workflow_mode':WorkflowMode.ONE_PASS_BASELINE})
    clients=[]
    def factory():client=model();clients.append(client);return client
    with transaction(conn):job=insert_job(conn,'INVESTIGATE',req,investigation_run_id(req),cfg)
    runner=JobRunner(settings(tmp_path),index,factory)
    runner.start()
    try:
        deadline=time.monotonic()+10
        while load_job(conn,job.job_id).status in ('QUEUED','RUNNING') and time.monotonic()<deadline:time.sleep(.02)
        assert load_job(conn,job.job_id).status=='SUCCEEDED'
        assert load_case(conn,req.case_id).execution_state=='AWAITING_REVIEW'
        assert len(clients)==1 and len(clients[0].calls)==1
    finally:runner.stop();conn.close()


def test_unproven_running_job_is_interrupted_never_queued_again(tmp_path,index):
    conn,req,_=setup(tmp_path);cfg=configuration(settings(tmp_path),index)
    with transaction(conn):job=insert_job(conn,'INVESTIGATE',req,investigation_run_id(req),cfg)
    claim_next(conn,uuid4().hex)
    reconcile_startup(conn)
    assert load_job(conn,job.job_id).status=='INTERRUPTED'
    assert claim_next(conn,uuid4().hex) is None
    conn.close()


def test_changed_server_configuration_fails_without_creating_model_client(tmp_path,index):
    conn,req,_=setup(tmp_path);cfg=configuration(settings(tmp_path),index)
    with transaction(conn):job=insert_job(conn,'INVESTIGATE',req,investigation_run_id(req),cfg.model_copy(update={'fingerprint':'b'*64}))
    runner=JobRunner(settings(tmp_path),index,lambda:pytest.fail('changed configuration dispatched'))
    runner.start()
    try:
        deadline=time.monotonic()+10
        while load_job(conn,job.job_id).status in ('QUEUED','RUNNING') and time.monotonic()<deadline:time.sleep(.02)
        assert load_job(conn,job.job_id).status=='FAILED'
        assert load_job(conn,job.job_id).failure_code=='CONFIG_CHANGED'
        assert load_case(conn,req.case_id).execution_state=='VALIDATED'
    finally:runner.stop();conn.close()


def test_completed_worker_closes_transport_and_can_restart(tmp_path,index):
    conn,req,_=setup(tmp_path)
    req=req.model_copy(update={'workflow_mode':WorkflowMode.ONE_PASS_BASELINE})
    closed=[]
    def factory():
        value=model()
        value.close=lambda:closed.append(True)
        return value
    runner=JobRunner(settings(tmp_path),index,factory)
    with transaction(conn):job=insert_job(conn,'INVESTIGATE',req,investigation_run_id(req),runner.config)
    runner.start()
    try:
        with pytest.raises(Conflict):runner.start()
        deadline=time.monotonic()+10
        while (load_job(conn,job.job_id).status in ('QUEUED','RUNNING') or not closed) and time.monotonic()<deadline:
            time.sleep(.02)
        assert load_job(conn,job.job_id).status=='SUCCEEDED' and closed==[True]
    finally:runner.stop()
    runner.start()
    try:assert runner.thread.is_alive()
    finally:runner.stop();conn.close()


def test_adapter_close_preserves_caller_owned_transport(monkeypatch):
    import httpx
    from adjudicator.llm.client import OpenAICompatibleClient
    owned=httpx.Client()
    monkeypatch.setattr('adjudicator.llm.client.httpx.Client',lambda:owned)
    client=OpenAICompatibleClient('https://example.invalid','synthetic-key','fake')
    client.close()
    assert owned.is_closed
    # Use a minimal caller-owned transport: close must never be invoked on it.
    class Borrowed:
        def close(self):pytest.fail('caller transport closed')
    OpenAICompatibleClient('https://example.invalid','synthetic-key','fake',http=Borrowed()).close()

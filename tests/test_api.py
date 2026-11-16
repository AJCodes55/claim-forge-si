"""Offline HTTP lifecycle, privacy boundaries and real background dispatch races."""
from contextlib import closing
import json
from pathlib import Path
import threading
import time
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from adjudicator.api.app import create_app
from adjudicator.contracts.api import StartInvestigationRequest
from adjudicator.contracts.schemas import ClaimInput, utcnow
from adjudicator.ingestion.intake import load_case
from adjudicator.retrieval.policy import load_policy
from adjudicator.storage.db import connect, transaction
from adjudicator.storage import api_jobs
from test_api_runtime import settings
from test_resume import model, queue, request as resume_request

FIX = Path(__file__).parent / 'fixtures'
BASE = 'http://127.0.0.1:8000'


@pytest.fixture(scope='module')
def index():
    return load_policy(Path(__file__).parents[1] / 'configs/policy_manifest.json')


def claim(index, case_id='http-case-001'):
    value = ClaimInput.model_validate_json((FIX / 'contracts/ClaimInput__structured_ready.json').read_text())
    return value.model_copy(update={'case_id': case_id, 'policy_id': index.policy_id,
                                    'policy_version': index.policy_version}).model_dump(mode='json')


def submit(client, index, case_id='http-case-001'):
    response = client.post('/api/cases', json={'claim': claim(index, case_id)})
    assert response.status_code == 201, response.text
    return response.json()


def start(client, case, action='http-start-001'):
    return client.post(f"/api/cases/{case['case_id']}/investigations", json={
        'action_id': action, 'case_id': case['case_id'], 'expected_case_version': case['version'],
        'workflow_mode': 'ONE_PASS_BASELINE'})


def wait(client, job):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        response = client.get(job['status_url'])
        assert response.status_code == 200, response.text
        value = response.json()
        if value['status'] not in ('QUEUED', 'RUNNING'):
            return value
        time.sleep(.01)
    pytest.fail('background job did not finish')


def test_http_intake_background_result_review_resume_and_exports(tmp_path, index):
    cfg = settings(tmp_path)
    clients = []
    def factory():
        value = model(30)
        clients.append(value)
        return value
    app = create_app(cfg, index=index, client_factory=factory)
    with TestClient(app, base_url=BASE) as client:
        case = submit(client, index)
        original = start(client, case)
        assert original.status_code == 202, original.text
        job = original.json()
        assert wait(client, job)['status'] == 'SUCCEEDED'
        assert len(clients) == 1
        replay = start(client, case)
        assert replay.status_code == 202 and replay.json()['job_id'] == job['job_id']
        saved = client.get(job['result_url'])
        assert saved.status_code == 200, saved.text
        parent = saved.json()
        detail = client.get(job['case_url']).json()
        assert detail['state']['execution_state'] == 'AWAITING_REVIEW'
        assert detail['confirmed_invoice'] == detail['claim']['invoice']
        scope = f"{job['case_url']}/runs/{job['run_id']}"
        status = client.get(scope + '/status').json()
        assert status['execution']['status'] == 'REVIEW' and status['is_current_run']
        assert '"response"' not in json.dumps(status)
        review = {'case_id': case['case_id'], 'run_id': job['run_id'], 'action_id': 'http-review-001',
            'expected_case_version': detail['state']['version'], 'reviewer_id': 'synthetic-reviewer',
            'decision': 'REQUEST_MORE_EVIDENCE', 'followup_question': 'Please add roof observations.',
            'followup_checks': [], 'submitted_at': utcnow().isoformat()}
        approved = client.post(job['case_url'] + '/reviews', json=review)
        assert approved.status_code == 200, approved.text
        resume = {'action_id': 'http-resume-001', 'case_id': case['case_id'], 'parent_run_id': job['run_id'],
            'review_action_id': review['action_id'], 'expected_case_version': approved.json()['version'],
            'additional_context': 'Synthetic inspection confirms lifted shingles after wind.'}
        response = client.post(job['case_url'] + '/resume', json=resume)
        assert response.status_code == 202, response.text
        child_job = response.json()
        assert child_job['run_id'] != job['run_id']
        assert wait(client, child_job)['status'] == 'SUCCEEDED'
        child = client.get(child_job['result_url']).json()
        assert child['counters']['model_calls'] == parent['counters']['model_calls'] + 1
        assert child['counters']['tokens_used'] == parent['counters']['tokens_used'] + 30
        assert client.post(job['case_url'] + '/resume', json=resume).json()['job_id'] == child_job['job_id']
        assert client.get(job['result_url']).json() == parent
        assert len(clients) == 2
        for kind in ('evidence', 'trace'):
            exported = client.get(scope + '/exports/' + kind)
            assert exported.status_code == 200, exported.text
            assert 'masking_key' not in exported.text and 'request_json' not in exported.text
        assert len(client.get(job['case_url'] + '/runs').json()) == 2
        assert len(client.get('/api/cases').json()) == 1


def test_model_block_does_not_block_http_and_cancel_wins_late_return(tmp_path, index):
    entered, release = threading.Event(), threading.Event()
    underlying = model()
    class Blocked:
        model_id = 'fake'
        def complete(self, *args, **kwargs):
            entered.set()
            assert release.wait(10)
            return underlying.complete(*args, **kwargs)
    app = create_app(settings(tmp_path), index=index, client_factory=Blocked)
    with TestClient(app, base_url=BASE) as client:
        try:
            case = submit(client, index)
            response = start(client, case)
            assert response.status_code == 202
            job = response.json()
            assert entered.wait(5)
            assert client.get(job['status_url']).json()['status'] == 'RUNNING'
            assert client.get(job['result_url']).json()['code'] == 'RESULT_NOT_READY'
            assert start(client, case).json()['job_id'] == job['job_id']
            changed = start(client, case, 'http-start-002')
            assert changed.status_code == 409
            detail = client.get(job['case_url']).json()['state']
            stale = client.post(job['case_url'] + '/cancel', json={
                'case_id': case['case_id'], 'expected_case_version': 999})
            assert stale.status_code == 409
            cancelled = client.post(job['case_url'] + '/cancel', json={
                'case_id': case['case_id'], 'expected_case_version': detail['version']})
            assert cancelled.status_code == 200, cancelled.text
            assert client.get(job['status_url']).json()['status'] == 'CANCELLED'
        finally:
            release.set()
    with closing(connect(settings(tmp_path).sqlite_path)) as conn:
        assert api_jobs.load_job(conn, job['job_id']).status == 'CANCELLED'
        assert load_case(conn, case['case_id']).execution_state == 'CANCELLED'
        assert conn.execute('SELECT result_json FROM evidence_runs').fetchone()[0] is None


@pytest.mark.parametrize('path,kwargs,code', [
    ('/api/cases', {'headers': {'Origin': 'https://evil.example'}}, 'ORIGIN_REJECTED'),
    ('/api/cases', {'headers': {'Origin': 'null'}}, 'ORIGIN_REJECTED'),
    ('/api/cases', {'headers': {'Host': 'evil.example'}}, 'HOST_REJECTED'),
    ('/api/cases', {'headers': {'Host': '127.0.0.1.evil.example'}}, 'HOST_REJECTED'),
])
def test_browser_origin_and_host_are_checked(tmp_path, index, path, kwargs, code):
    with TestClient(create_app(settings(tmp_path), index=index), base_url=BASE) as client:
        response = client.get(path, **kwargs)
        assert response.status_code == 403 and response.json()['code'] == code
        assert client.get(path, headers={'Origin': BASE}).status_code == 200


def test_invalid_inputs_unknown_fields_and_exceptions_do_not_echo_canaries(tmp_path, index):
    app = create_app(settings(tmp_path), index=index)
    @app.get('/private-failure')
    def explode():
        raise RuntimeError('CANARY_PRIVATE_EXCEPTION secret key value')
    with TestClient(app, base_url=BASE) as client:
        value = claim(index)
        value['incident_timezone'] = 'CANARY_PRIVATE_TIMEZONE'
        value['CANARY_PRIVATE_FIELD'] = 'CANARY_PRIVATE_VALUE'
        response = client.post('/api/cases', json={'claim': value})
        assert response.status_code == 422
        assert 'CANARY' not in response.text
        assert 'UNEXPECTED_FIELD' in response.text
        response = client.get('/private-failure')
        assert response.status_code == 500 and 'CANARY' not in response.text
        assert client.get('/.env').status_code == 404
        assert client.get('/var/adjudicator.sqlite3').status_code == 404


def test_request_size_media_limits_and_chunked_body(tmp_path, index):
    cfg = settings(tmp_path).model_copy(update={'upload_max_mb': 1})
    with TestClient(create_app(cfg, index=index), base_url=BASE) as client:
        assert client.post('/api/cases', content='not JSON').status_code == 415
        body = (b'x' * 65536 for _ in range(18))
        response = client.post('/api/cases', content=body, headers={'Content-Type': 'application/json'})
        assert response.status_code == 413
        response = client.post('/api/cases/pdf-case-001/uploads', files={'file': ('bad.pdf', b'not PDF')})
        assert response.status_code == 422 and response.json()['code'] == 'UNSUPPORTED_DOCUMENT'
        response = client.post('/api/cases/pdf-case-001/uploads', files={'file': ('huge.pdf', b'x' * (1024 * 1024 + 1))})
        assert response.status_code == 413
        assert not list(cfg.upload_root.glob('*'))


def test_foreign_case_run_and_path_body_scope_are_not_found(tmp_path, index):
    with TestClient(create_app(settings(tmp_path), index=index), base_url=BASE) as client:
        case = submit(client, index)
        job = start(client, case).json()
        assert wait(client, job)['status'] == 'SUCCEEDED'
        for suffix in ('status', 'result', 'exports/evidence', 'exports/trace'):
            response = client.get(f"/api/cases/foreign-case/runs/{job['run_id']}/{suffix}")
            assert response.status_code == 404, response.text
        response = client.post('/api/cases/foreign-case/cancel', json={
            'case_id': case['case_id'], 'expected_case_version': case['version']})
        assert response.status_code == 404


def test_queued_job_survives_server_restart_without_duplicate_dispatch(tmp_path, index):
    cfg = settings(tmp_path)
    app = create_app(cfg, index=index, client_factory=lambda: model())
    with TestClient(app, base_url=BASE) as client:
        case = submit(client, index)
    # Save acceptance as if the server stopped immediately after its transaction.
    body = StartInvestigationRequest(case_id=case['case_id'], action_id='restart-start-001',
                                    expected_case_version=case['version'], workflow_mode='ONE_PASS_BASELINE')
    with closing(connect(cfg.sqlite_path)) as conn, transaction(conn):
        accepted = api_jobs.insert_job(conn, 'INVESTIGATE', body,
            api_jobs.investigation_run_id(body), app.state.runner.config)
    clients = []
    def factory():
        value = model()
        clients.append(value)
        return value
    with TestClient(create_app(cfg, index=index, client_factory=factory), base_url=BASE) as client:
        assert wait(client, {'status_url': f'/api/jobs/{accepted.job_id}'})['status'] == 'SUCCEEDED'
    with TestClient(create_app(cfg, index=index, client_factory=lambda: pytest.fail('repeated completed call')),
                    base_url=BASE) as client:
        assert client.get(f'/api/jobs/{accepted.job_id}').json()['status'] == 'SUCCEEDED'
    assert len(clients) == 1


def test_pdf_upload_draft_confirmation_gate_and_opaque_filename(tmp_path, index):
    from pdf_factory import make_pdf, INVOICE_LINES
    cfg = settings(tmp_path)
    with TestClient(create_app(cfg, index=index), base_url=BASE) as client:
        upload = client.post('/api/cases/pdf-case-001/uploads',
            files={'file': ('../../.env', make_pdf([(INVOICE_LINES, False)]), 'application/pdf')})
        assert upload.status_code == 201, upload.text
        artifact = upload.json()['artifact_id']
        assert (cfg.upload_root / (artifact + '.pdf')).exists()
        value = claim(index, 'pdf-case-001')
        invoice = value.pop('invoice')
        value.update({'input_mode': 'PDF_UPLOAD', 'artifact_id': artifact})
        response = client.post('/api/cases', json={'claim': value})
        assert response.status_code == 201, response.text
        case = response.json()
        assert case['execution_state'] == 'AWAITING_INPUT_CONFIRMATION'
        assert start(client, case).json()['code'] == 'CONFIRMATION_REQUIRED'
        detail = client.get('/api/cases/pdf-case-001').json()
        assert detail['draft']['artifact_id'] == artifact and detail['confirmed_invoice'] is None
        confirmation = {'case_id': case['case_id'], 'action_id': 'confirm-http-001',
            'artifact_id': artifact, 'draft_version': case['draft_version'], 'expected_case_version': case['version'],
            'confirmed_invoice': invoice, 'discrepancy_note': 'Synthetic values reviewed and corrected manually.'}
        response = client.post('/api/cases/pdf-case-001/confirm', json=confirmation)
        assert response.status_code == 200, response.text
        assert response.json()['execution_state'] == 'VALIDATED'
        assert client.post('/api/cases/pdf-case-001/confirm', json=confirmation).json() == response.json()
        other = {**value, 'case_id': 'pdf-foreign-001'}
        assert client.post('/api/cases', json={'claim': other}).status_code == 404
        assert 'pdf-foreign-001' not in client.get('/api/cases').text


def test_duplicate_starts_race_to_one_durable_receipt(tmp_path, index):
    from concurrent.futures import ThreadPoolExecutor
    clients = []
    def factory():
        value = model()
        clients.append(value)
        return value
    with TestClient(create_app(settings(tmp_path), index=index, client_factory=factory), base_url=BASE) as client:
        case = submit(client, index)
        with ThreadPoolExecutor(max_workers=5) as pool:
            replies = list(pool.map(lambda _: start(client, case), range(5)))
        assert all(r.status_code == 202 for r in replies), [r.text for r in replies]
        assert len({r.json()['job_id'] for r in replies}) == 1
        assert wait(client, replies[0].json())['status'] == 'SUCCEEDED'
        assert len(clients) == 1


def test_queued_cancellation_prevents_any_dispatch_after_restart(tmp_path, index, monkeypatch):
    import adjudicator.api.runtime as runtime
    cfg = settings(tmp_path)
    with monkeypatch.context() as patch:
        patch.setattr(runtime, 'claim_next', lambda *a: None)
        with TestClient(create_app(cfg, index=index, client_factory=lambda: pytest.fail('cancelled queue dispatched')),
                        base_url=BASE) as client:
            case = submit(client, index)
            job = start(client, case).json()
            assert client.get(job['status_url']).json()['status'] == 'QUEUED'
            assert client.post(job['case_url'] + '/cancel', json={'case_id': case['case_id'],
                'expected_case_version': case['version']}).status_code == 200
    with TestClient(create_app(cfg, index=index, client_factory=lambda: pytest.fail('cancelled restart dispatched')),
                    base_url=BASE) as client:
        assert client.get(job['status_url']).json()['status'] == 'CANCELLED'
    with closing(connect(cfg.sqlite_path)) as conn:
        assert conn.execute('SELECT COUNT(*) FROM run_execution').fetchone()[0] == 0


@pytest.mark.parametrize('extra', [
    {'max_tokens': 999999}, {'course_llm_api_key': 'CANARY_HTTP_KEY'},
    {'fake_model': True}, {'chunks': []}, {'run_id': 'foreign-run'},
    {'expected_case_version': True}, {'expected_case_version': 1.0},
])
def test_http_cannot_override_execution_authority(tmp_path, index, extra):
    with TestClient(create_app(settings(tmp_path), index=index), base_url=BASE) as client:
        case = submit(client, index)
        value = {'case_id': case['case_id'], 'action_id': 'http-invalid-001',
                 'expected_case_version': case['version'], **extra}
        response = client.post(f"/api/cases/{case['case_id']}/investigations", json=value)
        assert response.status_code == 422 and 'CANARY' not in response.text
    with closing(connect(settings(tmp_path).sqlite_path)) as conn:
        assert conn.execute('SELECT COUNT(*) FROM api_jobs').fetchone()[0] == 0


def test_queue_capacity_returns_typed_error_without_creating_job(tmp_path, index, monkeypatch):
    original = api_jobs.insert_job
    monkeypatch.setattr(api_jobs, 'insert_job', lambda *a, **k: original(*a, **k, capacity=0))
    with TestClient(create_app(settings(tmp_path), index=index), base_url=BASE) as client:
        response = start(client, submit(client, index))
        assert response.status_code == 503 and response.json()['code'] == 'QUEUE_FULL'


def test_queue_write_failure_rolls_back_acceptance_and_never_dispatches(tmp_path, index, monkeypatch):
    import sqlite3
    cfg = settings(tmp_path)
    clients = []
    def factory():
        value = model()
        clients.append(value)
        return value
    original = api_jobs.insert_job
    def fail_after_insert(*args, **kwargs):
        original(*args, **kwargs)
        raise sqlite3.OperationalError('CANARY_PRIVATE_DATABASE_DETAIL')
    with TestClient(create_app(cfg, index=index, client_factory=factory), base_url=BASE) as client:
        case = submit(client, index)
        with monkeypatch.context() as patch:
            patch.setattr(api_jobs, 'insert_job', fail_after_insert)
            response = start(client, case)
        assert response.status_code == 503 and response.json()['code'] == 'DATABASE_UNAVAILABLE'
        assert 'CANARY' not in response.text
        with closing(connect(cfg.sqlite_path)) as conn:
            assert conn.execute('SELECT COUNT(*) FROM api_jobs').fetchone()[0] == 0
            assert conn.execute('SELECT COUNT(*) FROM run_execution').fetchone()[0] == 0
            assert load_case(conn, case['case_id']).execution_state == 'VALIDATED'
        assert not clients
        job = start(client, case).json()
        assert wait(client, job)['status'] == 'SUCCEEDED'
        assert len(clients) == 1


def test_http_recovery_cannot_steal_live_worker_or_override_lease_clock(tmp_path, index):
    entered, release = threading.Event(), threading.Event()
    clients = []
    class Blocked:
        model_id = 'fake'
        def __init__(self):
            self.inner = model()
            clients.append(self)
        def complete(self, *args, **kwargs):
            entered.set()
            assert release.wait(10)
            return self.inner.complete(*args, **kwargs)
    with TestClient(create_app(settings(tmp_path), index=index, client_factory=Blocked), base_url=BASE) as client:
        try:
            case = submit(client, index)
            job = start(client, case).json()
            assert entered.wait(5)
            state = client.get(job['case_url']).json()['state']
            body = {'case_id': case['case_id'], 'run_id': job['run_id'],
                    'expected_case_version': state['version'], 'action_id': 'recover-live-001'}
            response = client.post(job['case_url'] + '/recover', json=body)
            assert response.status_code == 409 and response.json()['code'] == 'CONFLICT'
            response = client.post(job['case_url'] + '/recover', json={**body, 'lease_clock': 99999999999})
            assert response.status_code == 422
            assert client.get(job['status_url']).json()['status'] == 'RUNNING'
            assert client.get(job['case_url']).json()['state']['version'] == state['version']
        finally:
            release.set()
        assert wait(client, job)['status'] == 'SUCCEEDED'
        assert len(clients) == 1 and len(clients[0].inner.calls) == 1


def test_cli_completed_resume_is_imported_as_completed_http_receipt(tmp_path, index):
    from adjudicator.workflows.resume import resume_case
    cfg = settings(tmp_path)
    with TestClient(create_app(cfg, index=index, client_factory=lambda: model()), base_url=BASE) as client:
        case = submit(client, index)
        job = start(client, case).json()
        assert wait(client, job)['status'] == 'SUCCEEDED'
        with closing(connect(cfg.sqlite_path)) as conn:
            waiting, action = queue(conn, case['case_id'])
            req = resume_request(waiting, action)
            result = resume_case(conn, req, index=index, client_factory=lambda: model())
        response = client.post(job['case_url'] + '/resume', json=req.model_dump(mode='json'))
        assert response.status_code == 202, response.text
        assert response.json()['status'] == 'SUCCEEDED'
        assert response.json()['run_id'] == result.run_id
        assert client.post(job['case_url'] + '/resume', json=req.model_dump(mode='json')).json() == response.json()


@pytest.mark.parametrize('site', ['during_model', 'after_result'])
def test_actual_process_crash_never_replays_claimed_model_work(tmp_path, index, site):
    cfg = settings(tmp_path)
    app = create_app(cfg, index=index)
    with TestClient(app, base_url=BASE) as client:
        case = submit(client, index)
    body = StartInvestigationRequest(case_id=case['case_id'], action_id='crash-start-001',
        expected_case_version=case['version'], workflow_mode='ONE_PASS_BASELINE')
    with closing(connect(cfg.sqlite_path)) as conn, transaction(conn):
        job = api_jobs.insert_job(conn, 'INVESTIGATE', body, api_jobs.investigation_run_id(body), app.state.runner.config)
    script = r'''
import os, sys, time
from pathlib import Path
from adjudicator.api.runtime import JobRunner
from adjudicator.workflows.durable import ExecutionSession
# Trusted fault fixture shortens dispatch deadlines, never the HTTP contract.
original_call = ExecutionSession.start_call
def short_call(self, kind, operation, deadline_s, request=None):
    return original_call(self, kind, operation, min(deadline_s, .1), request)
ExecutionSession.start_call = short_call
from adjudicator.retrieval.policy import load_policy
from adjudicator.settings import Settings
from adjudicator.llm.client import FakeModelClient, ModelReply
import adjudicator.workflows.investigation as investigation
import adjudicator.api.runtime as runtime
original = investigation.investigate_case
def short_lease(*args, **kwargs):
    return original(*args, **kwargs, lease_seconds=1)
investigation.investigate_case = short_lease
site = sys.argv[2]
if site == 'after_result':
    original_finish = runtime.finish_job
    def finish(conn, job, status, **kwargs):
        if status == 'SUCCEEDED': os._exit(73)
        return original_finish(conn, job, status, **kwargs)
    runtime.finish_job = finish
class Client(FakeModelClient):
    def complete(self, *args, **kwargs):
        if site == 'during_model': os._exit(73)
        return super().complete(*args, **kwargs)
cfg = Settings(_env_file=None, app_profile='test', weather_mode='REPLAYED', sqlite_path=Path(sys.argv[1]))
runner = JobRunner(cfg, load_policy(cfg.policy_manifest_path), lambda: Client([
    ModelReply(ok=True, model_id='fake', content='{"proposed_outcome":"READY_FOR_REVIEW","findings":[],"unresolved_issues":[]}', usage={'total_tokens':25})]))
runner.start()
while True: time.sleep(.01)
'''
    child = subprocess.run([sys.executable, '-c', script, str(cfg.sqlite_path), site],
        cwd=Path(__file__).parents[1], capture_output=True, text=True, timeout=15)
    assert child.returncode == 73, child.stderr
    if site == 'during_model':
        from adjudicator.storage.execution import load_execution
        with closing(connect(cfg.sqlite_path)) as conn:
            record = load_execution(conn, case_id=case['case_id'], run_id=job.run_id)
        delay = max(0, record.expires_at - time.time()) + .05
        assert delay < 8
        time.sleep(delay)
    with TestClient(create_app(cfg, index=index, client_factory=lambda: pytest.fail('crashed work repeated')),
                    base_url=BASE) as client:
        saved = client.get(f'/api/jobs/{job.job_id}').json()
        assert saved['status'] == ('INTERRUPTED' if site == 'during_model' else 'SUCCEEDED')
        status = client.get(f"/api/cases/{case['case_id']}/runs/{job.run_id}/status").json()
        if site == 'during_model':
            recovered = client.post(f"/api/cases/{case['case_id']}/recover", json={
                'case_id': case['case_id'], 'run_id': job.run_id,
                'expected_case_version': status['case_version'], 'action_id': 'recover-http-001'})
            assert recovered.status_code == 200, recovered.text
            assert recovered.json()['counters']['tokens_used'] is None
            assert client.get(f'/api/jobs/{job.job_id}').json()['status'] == 'INTERRUPTED'
        else:
            assert client.get(saved['result_url']).status_code == 200

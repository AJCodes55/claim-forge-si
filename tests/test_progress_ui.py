"""Case-scoped queued-job discovery and the browser progress state machine."""
from contextlib import closing
from pathlib import Path
import json

from fastapi.testclient import TestClient

from adjudicator.api.app import create_app
from adjudicator.api.runtime import configuration
from adjudicator.contracts.api import StartInvestigationRequest
from adjudicator.storage import api_jobs
from adjudicator.storage.db import connect, transaction
from test_api import BASE, index, submit, start, wait
from test_api_runtime import settings
from test_ui import node


def test_progress_javascript_state_machine():
    assert '# fail 0' in node('tests/ui/progress.test.mjs', '--test', '--test-reporter=tap')


def test_scoped_job_discovery_finds_queued_receipt_without_execution(tmp_path, index, monkeypatch):
    monkeypatch.setattr('adjudicator.api.runtime.claim_next', lambda *a: None)
    cfg = settings(tmp_path)
    with TestClient(create_app(cfg, index=index), base_url=BASE) as client:
        first = submit(client, index, 'queued-case-001')
        submit(client, index, 'other-case-001')
        job = start(client, first).json()
        response = client.get('/api/cases/queued-case-001/jobs')
        assert response.status_code == 200, response.text
        page = response.json()
        assert page['active']['job_id'] == job['job_id']
        assert page['items'][0]['run_id'] == job['run_id'] and page['items'][0]['status'] == 'QUEUED'
        assert client.get('/api/cases/queued-case-001/runs').json() == []
        assert client.get('/api/cases/other-case-001/jobs').json()['items'] == []
        assert client.get('/api/cases/missing-case/jobs').status_code == 404
        for query in ['limit=0', 'limit=101', 'offset=-1']:
            assert client.get('/api/cases/queued-case-001/jobs?' + query).status_code == 422
        assert not any(key in response.text for key in ['request_json', 'request_hash', 'owner', 'fingerprint'])
    with closing(connect(cfg.sqlite_path)) as conn:
        assert conn.execute('SELECT COUNT(*) FROM execution_calls').fetchone()[0] == 0


def test_active_receipt_is_discoverable_even_outside_selected_history_page(tmp_path, index, monkeypatch):
    monkeypatch.setattr('adjudicator.api.runtime.claim_next', lambda *a: None)
    cfg = settings(tmp_path)
    with TestClient(create_app(cfg, index=index), base_url=BASE) as client:
        case = submit(client, index)
        active = start(client, case).json()
        # Synthetic terminal receipts exercise pagination only; no result/label
        # is created or asserted. The active job must remain separately visible.
        with closing(connect(cfg.sqlite_path)) as conn, transaction(conn):
            for i in range(4):
                req = StartInvestigationRequest(case_id=case['case_id'], action_id=f'archived-action-{i}', expected_case_version=1)
                api_jobs.insert_job(conn, 'INVESTIGATE', req, api_jobs.investigation_run_id(req),
                                    configuration(cfg, index), completed=True)
        page = client.get(f"/api/cases/{case['case_id']}/jobs?limit=2&offset=1").json()
        assert page['active']['job_id'] == active['job_id']
        assert len(page['items']) == 2 and page['has_more']
        assert active['job_id'] not in [item['job_id'] for item in page['items']]


def test_terminal_discovery_reconciles_no_calls_and_status_exposes_saved_stop(tmp_path, index):
    cfg = settings(tmp_path)
    with TestClient(create_app(cfg, index=index), base_url=BASE) as client:
        case = submit(client, index)
        job = start(client, case).json()
        assert wait(client, job)['status'] == 'SUCCEEDED'
        page = client.get(f"/api/cases/{case['case_id']}/jobs").json()
        assert page['active'] is None and page['items'][0]['status'] == 'SUCCEEDED'
        state = client.get(f"/api/cases/{case['case_id']}/runs/{job['run_id']}/status").json()
        assert 'stop_reason' in state['execution']
        result = client.get(job['result_url']).json()
        assert result['stop_reason'] == client.get(job['case_url']).json()['state']['stop_reason']
        calls = state['execution']['counters']['model_calls']
        for _ in range(3):
            client.get(f"/api/cases/{case['case_id']}/jobs")
        later = client.get(f"/api/cases/{case['case_id']}/runs/{job['run_id']}/status").json()
        assert later['execution']['counters']['model_calls'] == calls

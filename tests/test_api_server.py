"""Real loopback Uvicorn process smoke test, synthetic input and fake model only."""
from contextlib import closing
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

import httpx


def test_cli_serves_real_http_without_external_calls(tmp_path):
    from adjudicator.contracts.schemas import ClaimInput
    from adjudicator.retrieval.policy import load_policy
    root = Path(__file__).parents[1]
    index = load_policy(root / 'configs/policy_manifest.json')
    with closing(socket.socket()) as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    env = dict(os.environ, SQLITE_PATH=str(tmp_path / 'server.sqlite3'),
               UPLOAD_ROOT=str(tmp_path / 'uploads'), PYTHONPATH=str(root / 'src'))
    process = subprocess.Popen([sys.executable, '-m', 'adjudicator.cli', 'serve', '--offline',
                                '--port', str(port)], cwd=root, env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        with httpx.Client(base_url=f'http://127.0.0.1:{port}', timeout=1, trust_env=False) as client:
            deadline = time.monotonic() + 15
            config = None
            while time.monotonic() < deadline:
                try:
                    response = client.get('/api/config')
                    if response.status_code == 200:
                        config = response.json()
                        break
                except httpx.TransportError:
                    pass
                time.sleep(.05)
            assert config is not None, 'local HTTP server failed to start'
            assert config['offline'] and config['model_id'] == 'fake-model'
            assert config['weather_mode'] == 'REPLAYED'
            response = client.post('/api/cases', json={'claim': ClaimInput.model_validate_json((root / 'tests/fixtures/contracts/ClaimInput__structured_ready.json').read_text()).model_copy(update={'case_id': 'socket-case-001', 'policy_id': index.policy_id, 'policy_version': index.policy_version}).model_dump(mode='json')})
            assert response.status_code == 201, response.text
            case = response.json()
            response = client.post('/api/cases/socket-case-001/investigations', json={
                'case_id': case['case_id'], 'action_id': 'socket-start-001',
                'expected_case_version': case['version'], 'workflow_mode': 'ONE_PASS_BASELINE'})
            assert response.status_code == 202, response.text
            job = response.json()
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                status = client.get(job['status_url']).json()
                if status['status'] not in ('QUEUED', 'RUNNING'):
                    break
                time.sleep(.02)
            assert status['status'] == 'SUCCEEDED'
            result = client.get(job['result_url'])
            assert result.status_code == 200 and result.json()['model_id'] == 'fake-model'
            assert client.get(job['case_url']).json()['state']['execution_state'] == 'AWAITING_REVIEW'
    finally:
        process.terminate()
        process.communicate(timeout=10)

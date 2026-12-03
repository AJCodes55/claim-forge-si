"""Packaged UI boundary and real JavaScript-to-Pydantic intake integration."""
import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from adjudicator.api.app import create_app
from adjudicator.contracts.schemas import ClaimInput, PDFConfirmationRequest
from adjudicator.storage.db import connect
from test_api import BASE, index
from test_api_runtime import settings

ROOT = Path(__file__).parents[1]


def test_start_page_places_new_claim_before_sample_examples(tmp_path, index):
    with TestClient(create_app(settings(tmp_path), index=index), base_url=BASE) as client:
        html = client.get('/').text
    assert html.index('id="start-blank"') < html.index('id="start-sample"')
    assert html.index('id="start-sample"') < html.index('id="dev-case-picker"')
    assert 'More examples' not in html


def test_claim_details_show_generated_identity_and_two_time_periods(tmp_path, index):
    with TestClient(create_app(settings(tmp_path), index=index), base_url=BASE) as client:
        html = client.get('/').text
    case_id = re.search(r'<input\b[^>]*\bid="case-id"[^>]*>', html)
    assert case_id and re.search(r'\breadonly\b', case_id[0])
    assert 'Policy source' not in html
    periods = re.search(r'<select\b[^>]*\bid="incident-period"[^>]*>(.*?)</select>', html, re.S)
    assert periods and re.findall(r'<option\b[^>]*>([^<]*)</option>', periods[1]) == ['AM', 'PM']


def test_only_named_packaged_ui_assets_are_exposed_with_csp(tmp_path, index):
    with TestClient(create_app(settings(tmp_path), index=index), base_url=BASE) as client:
        for path, media in [('/', 'text/html'), ('/ui/styles.css', 'text/css'),
                            ('/ui/app.mjs', 'text/javascript'), ('/ui/intake.mjs', 'text/javascript'),
                            ('/ui/progress-state.mjs', 'text/javascript'), ('/ui/progress-view.mjs', 'text/javascript'),
                            ('/ui/review-state.mjs', 'text/javascript'), ('/ui/review-view.mjs', 'text/javascript')]:
            response = client.get(path)
            assert response.status_code == 200
            assert response.headers['content-type'].startswith(media)
            assert "script-src 'self'" in response.headers['content-security-policy']
            assert "frame-ancestors 'none'" in response.headers['content-security-policy']
            assert response.headers['referrer-policy'] == 'no-referrer'
            assert response.headers['cache-control'] == 'no-store'
            assert 'unsafe-inline' not in response.headers['content-security-policy']
        for path in ['/ui/routes.py', '/ui/__init__.py', '/ui/../settings.py', '/ui/%2e%2e/.env',
                     '/data/policies/ho3_sample_policy_v1.pdf', '/var/uploads/private.pdf', '/.env']:
            assert client.get(path).status_code == 404
    conn = connect(settings(tmp_path).sqlite_path)
    try:
        assert conn.execute('SELECT COUNT(*) FROM api_jobs').fetchone()[0] == 0
        assert conn.execute('SELECT COUNT(*) FROM execution_calls').fetchone()[0] == 0
    finally:
        conn.close()


def node(script, *args):
    executable = shutil.which('node')
    if executable is None:
        pytest.skip('Node is optional for running JS builder tests; the browser UI itself does not need Node')
    result = subprocess.run([executable, *args, script], cwd=ROOT, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


def test_javascript_intake_builders_precision_validation_and_retry():
    output = node('tests/ui/intake.test.mjs', '--test', '--test-reporter=tap')
    assert '# fail 0' in output


def test_browser_builder_payloads_validate_and_drive_actual_intake_confirmation(tmp_path, index):
    script = r'''
import {buildSubmission,buildConfirmation} from './src/adjudicator/ui/intake.mjs';
const invoice={line_items:[{line_id:'L1',description:'SYNTHETIC roof repair',quantity:'2.1250',unit:'square',unit_price:'200.0000',stated_amount:'425.00'}],stated_total:'425.00'};
const raw={case_id:'ui-contract-001',incident_date:'2024-05-28',incident_hour:'5',incident_minute:'07',incident_period:'PM',incident_timezone:'America/Chicago',property_address:'1321 Commerce Street, Dallas, TX 75202',narrative:'SYNTHETIC: Wind damaged roof shingles.',input_mode:'STRUCTURED_ENTRY',invoice};
const config={policy_id:'HO3_TX_WIND_V1',policy_version:'2026.1'};
const body=buildSubmission(raw,config);
const detail={state:{case_id:'ui-pdf-001',version:1,execution_state:'AWAITING_INPUT_CONFIRMATION',artifact_id:'art_'+'a'.repeat(32),draft_version:1},draft:{artifact_id:'art_'+'a'.repeat(32),draft_version:1,gaps:[],invoice}};
console.log(JSON.stringify({body,confirmation:{...buildConfirmation(detail,invoice,''),action_id:'ui-confirm-001'}}));
'''
    value = json.loads(node(script, '--input-type=module', '-e'))
    ClaimInput.model_validate(value['body']['claim'])
    assert 'Commerce Street' not in json.dumps(value['body'])
    PDFConfirmationRequest.model_validate(value['confirmation'])
    cfg = settings(tmp_path)
    with TestClient(create_app(cfg, index=index), base_url=BASE) as client:
        response = client.post('/api/cases', json=value['body'])
        assert response.status_code == 201
        saved = client.get('/api/cases/ui-contract-001').json()
        assert (saved['claim']['policy_id'], saved['claim']['policy_version']) == (index.policy_id, index.policy_version)
        assert saved['claim']['incident_time'] == '2024-05-28T17:07:00-05:00'
        assert saved['claim']['incident_timezone'] == 'America/Chicago'
        assert saved['claim']['location'] == {'latitude': 32.78, 'longitude': -96.8}
        assert saved['confirmed_invoice']['line_items'][0]['quantity'] == '2.1250'
        assert saved['confirmed_invoice']['line_items'][0]['unit_price'] == '200.0000'
        assert saved['artifact'] is None
        # Replace only server-assigned refs after uploading the generated PDF.
        from pdf_factory import INVOICE_LINES, make_pdf
        artifact = client.post('/api/cases/ui-pdf-001/uploads',
            files={'file':('synthetic.pdf', make_pdf([(INVOICE_LINES, False)]))}).json()
        pdf = {**value['body']['claim'], 'case_id':'ui-pdf-001', 'input_mode':'PDF_UPLOAD',
               'artifact_id':artifact['artifact_id']}
        pdf.pop('invoice')
        assert client.post('/api/cases', json={'claim':pdf}).status_code == 201
        detail = client.get('/api/cases/ui-pdf-001').json()
        assert detail['artifact'] == artifact
        assert 'path' not in detail['artifact']
        confirmation = {**value['confirmation'], 'artifact_id':artifact['artifact_id'],
                        'discrepancy_note':'Synthetic invoice values manually reviewed and completed.'}
        response = client.post('/api/cases/ui-pdf-001/confirm', json=confirmation)
        assert response.status_code == 200, response.text
        assert client.post('/api/cases/ui-pdf-001/confirm', json=confirmation).json() == response.json()
    conn = connect(cfg.sqlite_path)
    try:
        assert conn.execute('SELECT COUNT(*) FROM api_jobs').fetchone()[0] == 0
        assert conn.execute('SELECT COUNT(*) FROM execution_calls').fetchone()[0] == 0
    finally:
        conn.close()

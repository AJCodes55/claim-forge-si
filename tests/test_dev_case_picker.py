"""Development-case picker: label-free projection, dev-only scope, normal intake path."""
import json
from pathlib import Path
from fastapi.testclient import TestClient
from adjudicator.api.app import create_app
from adjudicator.api.dev_cases import load_dev_cases, pdf_bytes
from adjudicator.storage.db import connect
from test_api import BASE, index
from test_api_runtime import settings

ROOT = Path(__file__).parents[1]
GRADER_ONLY = ('expected_outcome', 'rationale', 'rule_ids', 'arithmetic_ground_truth', 'required_evidence',
               'expected_confirmed_invoice', 'weather_event', 'weather_fixture', 'invoice_pdf', '_pdf')


def test_picker_lists_only_development_cases_without_labels(tmp_path, index):
    with TestClient(create_app(settings(tmp_path), index=index), base_url=BASE) as client:
        listing = client.get('/api/dev-cases').json()
        assert [c['source_case_id'] for c in listing] == [f'DEV-{n:03d}' for n in range(1, 13)]
        assert {c['input_mode'] for c in listing} == {'STRUCTURED_ENTRY', 'PDF_UPLOAD'}
        for case in listing:
            text = client.get('/api/dev-cases/' + case['source_case_id']).text
            assert not any(f'"{key}"' in text for key in GRADER_ONLY)
            assert 'READY_FOR_REVIEW' not in text and 'FLAGGED_FOR_INVESTIGATION' not in text
            # The form shows the story without the dataset's SYNTHETIC: marker; the file keeps it.
            assert 'SYNTHETIC' not in client.get('/api/dev-cases/' + case['source_case_id']).json()['claim']['narrative']
        for blocked in ('CORE-01', 'ATK-01', 'DEV-999', 'DEV-001%2F..', '..'):
            assert client.get('/api/dev-cases/' + blocked).status_code in (404, 422)
        assert client.get('/api/dev-cases/DEV-001/invoice.pdf').status_code == 404  # structured case
    conn = connect(settings(tmp_path).sqlite_path)
    try:
        assert conn.execute('SELECT COUNT(*) FROM cases').fetchone()[0] == 0  # reading never saves
    finally:
        conn.close()


def test_structured_dev_case_saves_through_normal_intake(tmp_path, index):
    with TestClient(create_app(settings(tmp_path), index=index), base_url=BASE) as client:
        value = client.get('/api/dev-cases/DEV-001').json()
        claim = {**value['claim'], 'case_id': 'DEV-001-a1b2c3d4'}
        response = client.post('/api/cases', json={'claim': claim, 'declarations': {**value['declarations'], 'case_id': claim['case_id']}})
        assert response.status_code == 201, response.text
        assert response.json()['execution_state'] == 'VALIDATED'


def test_pdf_dev_case_bytes_upload_and_await_human_confirmation(tmp_path, index):
    with TestClient(create_app(settings(tmp_path), index=index), base_url=BASE) as client:
        value = client.get('/api/dev-cases/DEV-002').json()
        assert 'invoice' not in value['claim']
        pdf = client.get('/api/dev-cases/DEV-002/invoice.pdf')
        assert pdf.status_code == 200 and pdf.headers['content-type'] == 'application/pdf'
        assert pdf.content == (ROOT / 'data/cases/pdf/DEV-002.pdf').read_bytes()
        case_id = 'DEV-002-a1b2c3d4'
        artifact = client.post(f'/api/cases/{case_id}/uploads', headers={'Origin': BASE},
                               files={'file': ('upload.pdf', pdf.content, 'application/pdf')})
        assert artifact.status_code == 201, artifact.text
        claim = {**value['claim'], 'case_id': case_id, 'artifact_id': artifact.json()['artifact_id']}
        saved = client.post('/api/cases', json={'claim': claim, 'declarations': {**value['declarations'], 'case_id': claim['case_id']}})
        assert saved.status_code == 201, saved.text
        assert saved.json()['execution_state'] == 'AWAITING_INPUT_CONFIRMATION'


def test_projection_rejects_other_splits_and_escaping_pdf_references(tmp_path, index):
    core = tmp_path / 'core.json'
    core.write_text((ROOT / 'data/cases/core_cases.json').read_text())
    assert load_dev_cases(index.policy_id, index.policy_version, core) == {}
    assert load_dev_cases(index.policy_id, index.policy_version, tmp_path / 'missing.json') == {}
    data = json.loads((ROOT / 'data/cases/dev_cases.json').read_text())
    assert load_dev_cases('OTHER_POLICY', index.policy_version) == {}
    case = {'_pdf': 'data/cases/pdf/DEV-002.pdf'}
    assert pdf_bytes(case, 10 * 1024 * 1024)[:4] == b'%PDF'
    assert pdf_bytes(case, 10) is None  # over the upload limit
    for reference in ('data/cases/core_cases.json', '../data/cases/pdf/DEV-002.pdf', '/etc/passwd',
                      'data/cases/pdf/../dev_cases.json', None):
        assert pdf_bytes({'_pdf': reference}, 10 * 1024 * 1024) is None
    assert len(data['cases']) == 12

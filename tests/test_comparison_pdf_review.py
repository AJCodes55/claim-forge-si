"""Synthetic development-only tests: no agent attestation of real human review."""
import importlib.util
import json
from pathlib import Path
import sqlite3
import sys

import pytest

ROOT=Path(__file__).resolve().parents[1]
DIRECTORY=ROOT/'eval/comparison'

@pytest.fixture
def review(monkeypatch):
    monkeypatch.syspath_prepend(str(DIRECTORY))
    spec=importlib.util.spec_from_file_location('pdf_review_fixture',DIRECTORY/'pdf_review.py')
    module=importlib.util.module_from_spec(spec);monkeypatch.setitem(sys.modules,spec.name,module);spec.loader.exec_module(module)
    return module

@pytest.fixture
def workspace(review):
    bundle=review.protocol.prepare()
    directory,manifest=review.prepare(bundle)
    assert len(manifest['cases'])==2
    assert all(e['status']=='AWAITING_INPUT_CONFIRMATION' for e in manifest['cases'])
    return directory,manifest


def submission(directory,case_id='DEV-002'):
    path=directory/case_id/'review.json'
    data=json.loads(path.read_text())
    # These are independently supplied synthetic test values, intentionally
    # edited from extraction. No grading/reference invoice is ever read here.
    invoice=json.loads((ROOT/'tests/fixtures/contracts/ClaimInput__structured_ready.json').read_text())['invoice']
    data.update(reviewer_id='synthetic-test-reviewer',reviewed_source_pdf=True)
    data['confirmation'].update(confirmed_invoice=invoice,discrepancy_note='Synthetic edited input for regression test only.')
    path.write_text(json.dumps(data),encoding='utf-8')
    return path,data


def test_prepare_keeps_real_extraction_unconfirmed_without_workflow_or_grader_answers(review,workspace):
    directory,manifest=workspace
    result=review.status(directory)
    assert (result['confirmed'],result['pending'],result['failed'])==(0,2,0)
    assert result['model_calls']==result['workflows_executed']==0
    for entry in manifest['cases']:
        path=directory/entry['source_case_id'];template=json.loads((path/'review.json').read_text())
        draft=json.loads((path/'draft.json').read_text())
        assert template['reviewed_source_pdf'] is False and template['reviewer_id']==''
        assert template['confirmation']['confirmed_invoice']==draft['invoice']
        with sqlite3.connect(path/'intake.sqlite3') as conn:
            assert conn.execute('SELECT COUNT(*) FROM confirmed_invoices').fetchone()[0]==0
            assert conn.execute('SELECT COUNT(*) FROM evidence_runs').fetchone()[0]==0
        assert not any(key in (path/'review.json').read_text() for key in ['reference_confirmed_invoice','expected_outcome','rationale'])


def test_explicit_test_submission_is_atomic_idempotent_and_restart_verifiable(review,workspace):
    directory,_=workspace;submission(directory)
    receipt=review.confirm(directory,case_id='DEV-002')
    assert receipt==review.confirm(directory,case_id='DEV-002')
    result=review.status(directory)
    assert (result['confirmed'],result['pending'],result['failed'])==(1,1,0)
    assert result['cases'][0]['receipt']==receipt
    with sqlite3.connect(directory/'DEV-002/intake.sqlite3') as conn:
        assert conn.execute('SELECT COUNT(*) FROM confirmed_invoices').fetchone()[0]==1
        assert conn.execute('SELECT COUNT(*) FROM evaluation_pdf_reviews').fetchone()[0]==1
        assert conn.execute('SELECT COUNT(*) FROM evidence_runs').fetchone()[0]==0


@pytest.mark.parametrize('change',['unreviewed','numeric_attestation','case','artifact','draft','version','source_hash','draft_hash','extra_answer','missing_note'])
def test_invalid_reviews_never_confirm_any_invoice(review,workspace,change):
    directory,_=workspace;path,data=submission(directory)
    if change=='unreviewed':data['reviewed_source_pdf']=False
    elif change=='numeric_attestation':data['reviewed_source_pdf']=1
    elif change=='case':data['confirmation']['case_id']='DEV-012'
    elif change=='artifact':data['confirmation']['artifact_id']='art_'+'0'*32
    elif change=='draft':data['confirmation']['draft_version']=2
    elif change=='version':data['confirmation']['expected_case_version']=2
    elif change=='source_hash':data['source_sha256']='0'*64
    elif change=='draft_hash':data['draft_sha256']='0'*64
    elif change=='extra_answer':data['expected_outcome']='READY_FOR_REVIEW'
    else:data['confirmation']['discrepancy_note']=None
    path.write_text(json.dumps(data))
    with pytest.raises(Exception):review.confirm(directory,case_id='DEV-002')
    with sqlite3.connect(directory/'DEV-002/intake.sqlite3') as conn:
        assert conn.execute('SELECT COUNT(*) FROM confirmed_invoices').fetchone()[0]==0
        assert conn.execute('SELECT COUNT(*) FROM evaluation_pdf_reviews').fetchone()[0]==0


def test_different_content_for_duplicate_action_is_rejected(review,workspace):
    directory,_=workspace;path,data=submission(directory)
    receipt=review.confirm(directory,case_id='DEV-002')
    data['reviewer_id']='different-test-reviewer';path.write_text(json.dumps(data))
    with pytest.raises(review.protocol.ProtocolError,match='different content'):review.confirm(directory,case_id='DEV-002')
    assert review.status(directory)['cases'][0]['receipt']==receipt


def test_audit_write_failure_rolls_back_product_confirmation(review,workspace):
    directory,_=workspace;submission(directory)
    with sqlite3.connect(directory/'DEV-002/intake.sqlite3') as conn:
        conn.execute("CREATE TRIGGER fail_review BEFORE INSERT ON evaluation_pdf_reviews BEGIN SELECT RAISE(ABORT,'synthetic fault'); END")
    with pytest.raises(sqlite3.IntegrityError):review.confirm(directory,case_id='DEV-002')
    with sqlite3.connect(directory/'DEV-002/intake.sqlite3') as conn:
        assert conn.execute('SELECT COUNT(*) FROM confirmed_invoices').fetchone()[0]==0
        assert conn.execute('SELECT COUNT(*) FROM actions').fetchone()[0]==0
    assert review.status(directory)['pending']==2


@pytest.mark.parametrize('target',['stored_pdf','draft','claim','invoice'])
def test_source_or_saved_intake_drift_invalidates_checkpoint(review,workspace,target):
    directory,manifest=workspace;submission(directory)
    if target=='invoice':review.confirm(directory,case_id='DEV-002')
    if target=='stored_pdf':
        entry=manifest['cases'][0]
        path=directory/'DEV-002/uploads'/(entry['artifact_id']+'.pdf');path.write_bytes(path.read_bytes()+b' changed')
    else:
        with sqlite3.connect(directory/'DEV-002/intake.sqlite3') as conn:
            if target=='draft':
                data=json.loads(conn.execute('SELECT draft_json FROM invoice_drafts').fetchone()[0]);data['warnings'].append('changed')
                conn.execute('UPDATE invoice_drafts SET draft_json=?',(json.dumps(data),))
            elif target=='claim':
                data=json.loads(conn.execute('SELECT claim_json FROM cases').fetchone()[0]);data['narrative']='Changed synthetic narrative.'
                conn.execute('UPDATE cases SET claim_json=?',(json.dumps(data),))
            else:
                data=json.loads(conn.execute('SELECT invoice_json FROM confirmed_invoices').fetchone()[0]);data['stated_total']='1.00'
                conn.execute('UPDATE confirmed_invoices SET invoice_json=?',(json.dumps(data),))
    assert review.status(directory)['failed']==1
    with pytest.raises(Exception):review.confirm(directory,case_id='DEV-002')


def test_case_selection_and_workspace_paths_are_bounded(review,workspace,tmp_path):
    directory,_=workspace
    with pytest.raises(review.protocol.ProtocolError):review.confirm(directory,case_id='../DEV-002')
    with pytest.raises(review.protocol.ProtocolError):review.status(tmp_path)
    with pytest.raises(review.protocol.ProtocolError):review.prepare(directory,split='unexpected')


def test_extraction_failure_remains_visible_and_never_authoritative(review,monkeypatch):
    bundle=review.protocol.prepare()
    def broken(*a,**k):raise RuntimeError('untrusted diagnostic must not be exported')
    monkeypatch.setattr(review,'submit_claim',broken)
    directory,manifest=review.prepare(bundle)
    report=review.status(directory)
    assert report['failed']==2 and report['pending']==report['confirmed']==0
    assert all(e['failure_type']=='RuntimeError' for e in manifest['cases'])
    assert 'untrusted diagnostic' not in (directory/'workspace.json').read_text()


def test_input_artifact_replacement_after_verify_rejected_before_upload(review,monkeypatch):
    bundle=review.protocol.prepare();real=review.protocol.verify
    def changed(path):
        metadata=real(path);artifact=Path(path)/'inputs.jsonl';artifact.write_bytes(artifact.read_bytes()+b'{}\n');return metadata
    monkeypatch.setattr(review.protocol,'verify',changed)
    monkeypatch.setattr(review,'store_upload',lambda *a,**k:pytest.fail('changed artifact upload'))
    with pytest.raises(review.protocol.ProtocolError,match='changed before PDF intake'):review.prepare(bundle)


@pytest.mark.parametrize('field,value',[('source_case_id','DEV-012'),('protocol_hash','0'*64),('reviewer_id','forged-test-reviewer'),('reviewed_source_pdf',False),('request_hash','0'*64)])
def test_receipt_content_drift_is_not_reported_as_confirmed(review,workspace,field,value):
    directory,_=workspace;submission(directory);review.confirm(directory,case_id='DEV-002')
    with sqlite3.connect(directory/'DEV-002/intake.sqlite3') as conn:
        receipt=json.loads(conn.execute('SELECT receipt_json FROM evaluation_pdf_reviews').fetchone()[0])
        receipt[field]=value
        conn.execute('UPDATE evaluation_pdf_reviews SET receipt_json=?',(json.dumps(receipt),))
    report=review.status(directory)
    assert report['confirmed']==0 and report['failed']==1
    with pytest.raises(Exception):review.confirm(directory,case_id='DEV-002')


@pytest.mark.parametrize('target',['claim_artifact','artifact_metadata','pending_version'])
def test_extra_identity_drift_blocks_confirmation_and_status(review,workspace,target):
    directory,_=workspace;submission(directory)
    with sqlite3.connect(directory/'DEV-002/intake.sqlite3') as conn:
        if target=='claim_artifact':
            data=json.loads(conn.execute('SELECT claim_json FROM cases').fetchone()[0]);data['artifact_id']='art_'+'0'*32
            conn.execute('UPDATE cases SET claim_json=?',(json.dumps(data),))
        elif target=='artifact_metadata':conn.execute("UPDATE artifacts SET sha256=?",('0'*64,))
        else:
            data=json.loads(conn.execute('SELECT state_json FROM cases').fetchone()[0]);data['version']=2
            conn.execute('UPDATE cases SET state_json=?,version=2',(json.dumps(data),))
    assert review.status(directory)['failed']==1
    with pytest.raises(review.protocol.ProtocolError):review.confirm(directory,case_id='DEV-002')
    with sqlite3.connect(directory/'DEV-002/intake.sqlite3') as conn:
        assert conn.execute('SELECT COUNT(*) FROM confirmed_invoices').fetchone()[0]==0


@pytest.mark.parametrize('different_action',[False,True])
def test_concurrent_confirmation_commits_exactly_one_invoice_and_receipt(review,workspace,monkeypatch,different_action):
    from concurrent.futures import ThreadPoolExecutor
    import threading
    directory,_=workspace;path,data=submission(directory)
    barrier=threading.Barrier(2);real=review.ReviewSubmission.model_validate_json
    def synchronized(value):
        loaded=json.loads(value)
        if threading.current_thread().name.endswith('_1') and different_action:
            loaded['confirmation']['action_id']='another-test-action'
        result=real(json.dumps(loaded));barrier.wait(timeout=15);return result
    # Synchronize both callers after they read valid requests but before the
    # write transaction. Receipt reconstruction must not join that barrier.
    original_check=review._check_receipt
    local=threading.local()
    def checked(*a,**kw):
        local.checking=True
        try:return original_check(*a,**kw)
        finally:local.checking=False
    def validation(value):return real(value) if getattr(local,'checking',False) else synchronized(value)
    monkeypatch.setattr(review.ReviewSubmission,'model_validate_json',validation)
    monkeypatch.setattr(review,'_check_receipt',checked)
    def run():
        try:return review.confirm(directory,case_id='DEV-002')
        except Exception as failure:return type(failure).__name__
    with ThreadPoolExecutor(max_workers=2,thread_name_prefix='review-race') as pool:
        results=list(pool.map(lambda _:run(),range(2)))
    receipts=[r for r in results if isinstance(r,dict)]
    assert len(receipts)==(1 if different_action else 2)
    if not different_action:assert receipts[0]==receipts[1]
    with sqlite3.connect(directory/'DEV-002/intake.sqlite3') as conn:
        assert conn.execute('SELECT COUNT(*) FROM confirmed_invoices').fetchone()[0]==1
        assert conn.execute('SELECT COUNT(*) FROM evaluation_pdf_reviews').fetchone()[0]==1
        assert conn.execute('SELECT COUNT(*) FROM actions').fetchone()[0]==1


def test_status_report_replacement_is_atomic_and_preserves_previous_report_on_failure(review,workspace,monkeypatch):
    directory,_=workspace;target,report=review.save_status(directory);before=target.read_bytes()
    assert json.loads(before)==report
    def blocked(*a):raise OSError('synthetic replace fault')
    monkeypatch.setattr(review.os,'replace',blocked)
    with pytest.raises(OSError):review.save_status(directory)
    assert target.read_bytes()==before and not list(directory.glob('.status-*.tmp'))


def test_report_link_is_rejected_without_touching_its_target(review,workspace,monkeypatch,tmp_path):
    directory,_=workspace;outside=tmp_path/'protected.json';outside.write_text('unchanged')
    # Exercise the link-rejection branch without requiring Windows symlink rights.
    real=Path.is_symlink
    monkeypatch.setattr(Path,'is_symlink',lambda p: p==directory/'status.json' or real(p))
    with pytest.raises(review.protocol.ProtocolError,match='local'):review.save_status(directory)
    assert outside.read_text()=='unchanged'
    assert not (directory/'status.json').exists()


def test_new_process_verifies_saved_synthetic_confirmation(review,workspace):
    import subprocess
    directory,_=workspace;submission(directory);review.confirm(directory,case_id='DEV-002')
    value=subprocess.run([sys.executable,str(DIRECTORY/'pdf_review.py'),'status',str(directory)],cwd=ROOT,capture_output=True,text=True,timeout=30)
    assert value.returncode==0,value.stdout
    output=json.loads(value.stdout)
    assert (output['confirmed'],output['pending'],output['failed'])==(1,1,0)
    assert output['model_calls']==output['workflows_executed']==0

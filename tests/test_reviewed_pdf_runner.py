"""Consume synthetic development review fixtures, never fabricate real human review."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3

import pytest

from test_comparison_runner import runner
from test_comparison_pdf_review import submission


@pytest.fixture
def reviewed_inputs(runner):
    bundle=runner.protocol.prepare()
    workspace,manifest=runner.pdf_review.prepare(bundle)
    return bundle,workspace,manifest


def test_two_reviewed_development_pdfs_run_three_modes_with_intact_lineage(runner,reviewed_inputs):
    bundle,workspace,manifest=reviewed_inputs
    receipts={}
    for entry in manifest['cases']:
        case_id=entry['source_case_id'];submission(workspace,case_id)
        receipts[case_id]=runner.pdf_review.confirm(workspace,case_id=case_id)
    directory,report=runner.dry_run(bundle,pdf_review_workspace=workspace)
    assert (report['planned'],report['saved_review'],report['blocked'],report['failed'])==(36,36,0,0)
    assert report['status']=='OFFLINE_DEVELOPMENT_CHECKED' and report['quality_metrics'] is False
    assert report['pdf_review_workspace']==workspace.name
    groups={g['source_case_id']:g for g in report['source_groups']}
    for case_id,receipt in receipts.items():
        group=groups[case_id]
        assert group['review_checkpoint']['request_hash']==receipt['request_hash']
        assert group['review_checkpoint']['receipt_hash']==runner.protocol.digest(runner.protocol.canonical(receipt).encode())
        original=workspace/case_id/'intake.sqlite3'
        with closing(sqlite3.connect(original)) as conn:
            assert conn.execute('SELECT COUNT(*) FROM evidence_runs').fetchone()[0]==0
            assert conn.execute('SELECT COUNT(*) FROM confirmed_invoices').fetchone()[0]==1
        packets=[]
        for database in (directory/case_id).glob('eval-*/run.sqlite3'):
            with closing(sqlite3.connect(database)) as conn:
                packets.append(conn.execute('SELECT packet_json FROM evidence_runs').fetchone()[0])
                assert json.loads(conn.execute('SELECT draft_json FROM invoice_drafts').fetchone()[0])['extractor_version']=='layout-v2-injection-screen'
        assert len(packets)==3 and len(set(packets))==1
        copied=directory/case_id/'uploads'/(receipt['artifact_id']+'.pdf')
        assert runner.protocol.file_hash(copied)==receipt['source_sha256']
        with closing(sqlite3.connect(directory/case_id/'intake.sqlite3')) as conn:
            assert conn.execute('SELECT COUNT(*) FROM evidence_runs').fetchone()[0]==0
            assert json.loads(conn.execute('SELECT invoice_json FROM confirmed_invoices').fetchone()[0])==receipt['confirmed_invoice']
    assert runner.pdf_review.status(workspace)['confirmed']==2


def test_pending_reviews_stay_blocked_without_creating_comparison_intake(runner,reviewed_inputs,monkeypatch):
    bundle,workspace,_=reviewed_inputs
    monkeypatch.setattr(runner,'fake_client',lambda:pytest.fail('pending PDF model dispatch'))
    directory,report=runner.dry_run(bundle,case_id='DEV-002',pdf_review_workspace=workspace)
    assert (report['saved_review'],report['blocked'],report['failed'])==(0,3,0)
    assert not list(directory.rglob('*.sqlite3'))


@pytest.mark.parametrize('target',['invoice','receipt','upload','no_receipt'])
def test_invalid_supplied_review_fails_all_modes_without_dispatch(runner,reviewed_inputs,monkeypatch,target):
    bundle,workspace,_=reviewed_inputs;submission(workspace)
    receipt=runner.pdf_review.confirm(workspace,case_id='DEV-002')
    if target=='upload':
        upload=workspace/'DEV-002/uploads'/(receipt['artifact_id']+'.pdf');upload.write_bytes(upload.read_bytes()+b'changed')
    else:
        with sqlite3.connect(workspace/'DEV-002/intake.sqlite3') as conn:
            if target=='invoice':
                invoice=dict(receipt['confirmed_invoice']);invoice['stated_total']='1.00'
                conn.execute('UPDATE confirmed_invoices SET invoice_json=?',(json.dumps(invoice),))
            elif target=='receipt':
                receipt['request_hash']='0'*64
                conn.execute('UPDATE evaluation_pdf_reviews SET receipt_json=?',(json.dumps(receipt),))
            else:conn.execute('DELETE FROM evaluation_pdf_reviews')
    monkeypatch.setattr(runner,'fake_client',lambda:pytest.fail('invalid PDF model dispatch'))
    directory,report=runner.dry_run(bundle,case_id='DEV-002',pdf_review_workspace=workspace)
    assert report['status']=='FAILED' and (report['saved_review'],report['blocked'],report['failed'])==(0,0,3)
    finals=[json.loads(line) for line in (directory/'tasks.jsonl').read_text().splitlines()]
    assert len(finals)==3 and all(v['model_calls']==0 for v in finals)


def test_incompatible_review_workspace_rejects_before_any_mode_dispatch(runner,reviewed_inputs,monkeypatch):
    bundle,workspace,_=reviewed_inputs
    path=workspace/'workspace.json';data=json.loads(path.read_text());data['protocol_hash']='0'*64;path.write_text(json.dumps(data))
    monkeypatch.setattr(runner,'fake_client',lambda:pytest.fail('incompatible checkpoint dispatch'))
    with pytest.raises(runner.protocol.ProtocolError):runner.dry_run(bundle,pdf_review_workspace=workspace)


def test_frozen_selection_stays_disabled_even_with_review_workspace(runner,reviewed_inputs,monkeypatch):
    bundle,workspace,_=reviewed_inputs
    monkeypatch.setattr(runner,'fake_client',lambda:pytest.fail('frozen checkpoint dispatch'))
    with pytest.raises(runner.protocol.ProtocolError,match='only development'):
        runner.dry_run(bundle,case_id='CORE-02',pdf_review_workspace=workspace)


def test_partial_review_set_keeps_pending_pdf_in_denominator(runner,reviewed_inputs):
    bundle,workspace,_=reviewed_inputs;submission(workspace)
    runner.pdf_review.confirm(workspace,case_id='DEV-002')
    _,report=runner.dry_run(bundle,pdf_review_workspace=workspace)
    assert (report['planned'],report['saved_review'],report['blocked'],report['failed'])==(36,33,3,0)


def test_snapshot_copy_rejects_existing_destination_and_changed_input(runner,reviewed_inputs):
    bundle,workspace,_=reviewed_inputs;submission(workspace)
    runner.pdf_review.confirm(workspace,case_id='DEV-002')
    metadata=runner.protocol.verify(bundle)
    row=next(json.loads(line) for line in (bundle/'inputs.jsonl').read_text().splitlines() if json.loads(line)['source_case_id']=='DEV-002')
    destination=workspace/'existing';destination.mkdir()
    with pytest.raises(runner.protocol.ProtocolError,match='already exists'):
        runner.pdf_review.copy_confirmed_intake(workspace,row=row,protocol_hash=metadata['protocol_hash'],destination=destination)
    row['claim']['narrative']='Changed synthetic source facts.'
    with pytest.raises(runner.protocol.ProtocolError,match='differs from runner input'):
        runner.pdf_review.copy_confirmed_intake(workspace,row=row,protocol_hash=metadata['protocol_hash'],destination=workspace/'fresh')
    assert not (workspace/'fresh').exists()


def test_forged_status_export_does_not_authorize_pending_pdf(runner,reviewed_inputs,monkeypatch):
    bundle,workspace,_=reviewed_inputs
    (workspace/'status.json').write_text(json.dumps({'confirmed':2,'cases':[{'source_case_id':'DEV-002','status':'CONFIRMED'}]}))
    monkeypatch.setattr(runner,'fake_client',lambda:pytest.fail('forged status dispatched'))
    _,report=runner.dry_run(bundle,case_id='DEV-002',pdf_review_workspace=workspace)
    assert (report['blocked'],report['saved_review'],report['failed'])==(3,0,0)


def test_post_copy_integrity_failure_never_dispatches_or_replays(runner,reviewed_inputs,monkeypatch):
    bundle,workspace,_=reviewed_inputs;submission(workspace)
    runner.pdf_review.confirm(workspace,case_id='DEV-002')
    real=runner.pdf_review._check_receipt;calls=[]
    def broken(*a,**kw):
        calls.append(True)
        if len(calls)==2:raise RuntimeError('synthetic clone verification failure')
        return real(*a,**kw)
    monkeypatch.setattr(runner.pdf_review,'_check_receipt',broken)
    monkeypatch.setattr(runner,'fake_client',lambda:pytest.fail('unverified clone dispatched'))
    directory,report=runner.dry_run(bundle,case_id='DEV-002',pdf_review_workspace=workspace)
    assert len(calls)==2 and (report['failed'],report['saved_review'],report['blocked'])==(3,0,0)
    assert report['status']=='FAILED'
    assert 'synthetic clone' not in (directory/'tasks.jsonl').read_text()
    with closing(sqlite3.connect(workspace/'DEV-002/intake.sqlite3')) as conn:
        assert conn.execute('SELECT COUNT(*) FROM evidence_runs').fetchone()[0]==0


def test_copy_helper_rejects_frozen_split_without_opening_a_review_database(runner,reviewed_inputs):
    bundle,workspace,_=reviewed_inputs;metadata=runner.protocol.verify(bundle)
    with pytest.raises(runner.protocol.ProtocolError,match='only development PDF'):
        runner.pdf_review.copy_confirmed_intake(workspace,row={'split':'core','pdf':{}},
            protocol_hash=metadata['protocol_hash'],destination=workspace/'frozen-copy')
    assert not (workspace/'frozen-copy').exists()


def test_oversized_upload_invalidates_pdf_before_copy(runner,reviewed_inputs,monkeypatch):
    bundle,workspace,manifest=reviewed_inputs;submission(workspace)
    runner.pdf_review.confirm(workspace,case_id='DEV-002')
    upload=workspace/'DEV-002/uploads'/(manifest['cases'][0]['artifact_id']+'.pdf')
    with upload.open('r+b') as file:file.truncate(10*1024*1024+1)
    monkeypatch.setattr(runner,'fake_client',lambda:pytest.fail('oversized upload dispatched'))
    _,report=runner.dry_run(bundle,case_id='DEV-002',pdf_review_workspace=workspace)
    assert (report['failed'],report['saved_review'],report['blocked'])==(3,0,0)


def test_copied_pdf_drift_fails_before_mode_dispatch(runner,reviewed_inputs,monkeypatch):
    bundle,workspace,_=reviewed_inputs;submission(workspace)
    runner.pdf_review.confirm(workspace,case_id='DEV-002')
    real=runner.pdf_review._uploaded_pdf
    def changed(directory,entry):
        if directory!=workspace/'DEV-002/uploads':
            path=directory/(entry['artifact_id']+'.pdf');path.write_bytes(b'synthetic broken copy')
        return real(directory,entry)
    monkeypatch.setattr(runner.pdf_review,'_uploaded_pdf',changed)
    monkeypatch.setattr(runner,'fake_client',lambda:pytest.fail('corrupted copy dispatched'))
    _,report=runner.dry_run(bundle,case_id='DEV-002',pdf_review_workspace=workspace)
    assert (report['saved_review'],report['failed'],report['blocked'])==(0,3,0)
    assert runner.pdf_review.status(workspace)['confirmed']==1


def test_backup_uses_one_read_snapshot_despite_concurrent_source_edit(runner,reviewed_inputs,monkeypatch):
    bundle,workspace,manifest=reviewed_inputs;submission(workspace)
    receipt=runner.pdf_review.confirm(workspace,case_id='DEV-002')
    metadata=runner.protocol.verify(bundle)
    row=next(json.loads(line) for line in (bundle/'inputs.jsonl').read_text().splitlines() if json.loads(line)['source_case_id']=='DEV-002')
    real=runner.pdf_review._uploaded_pdf;calls=[]
    def edited(directory,entry):
        data=real(directory,entry)
        if directory==workspace/'DEV-002/uploads':
            calls.append(True)
            if len(calls)==2:
                # A second connection commits after the source read transaction
                # has validated its receipt. Backup must retain that pinned view.
                invoice=dict(receipt['confirmed_invoice']);invoice['stated_total']='1.00'
                with sqlite3.connect(workspace/'DEV-002/intake.sqlite3',timeout=5) as writer:
                    writer.execute('UPDATE confirmed_invoices SET invoice_json=?',(json.dumps(invoice),))
        return data
    monkeypatch.setattr(runner.pdf_review,'_uploaded_pdf',edited)
    destination=workspace/'concurrent-copy'
    assert runner.pdf_review.copy_confirmed_intake(workspace,row=row,protocol_hash=metadata['protocol_hash'],destination=destination)==receipt
    assert len(calls)==2
    with closing(sqlite3.connect(destination/'intake.sqlite3')) as conn:
        assert json.loads(conn.execute('SELECT invoice_json FROM confirmed_invoices').fetchone()[0])==receipt['confirmed_invoice']
        assert conn.execute('SELECT COUNT(*) FROM evidence_runs').fetchone()[0]==0
    assert runner.pdf_review.status(workspace)['failed']==1


def test_unrelated_case_in_review_snapshot_rejects_without_dispatch(runner,reviewed_inputs,monkeypatch):
    bundle,workspace,_=reviewed_inputs;submission(workspace)
    runner.pdf_review.confirm(workspace,case_id='DEV-002')
    with sqlite3.connect(workspace/'DEV-002/intake.sqlite3') as conn:
        conn.execute("INSERT INTO cases SELECT 'unexpected-case',version,claim_json,state_json FROM cases LIMIT 1")
    monkeypatch.setattr(runner,'fake_client',lambda:pytest.fail('cross-case snapshot dispatched'))
    _,report=runner.dry_run(bundle,case_id='DEV-002',pdf_review_workspace=workspace)
    assert (report['saved_review'],report['failed'],report['blocked'])==(0,3,0)


def test_copy_write_failure_retains_failure_without_touching_review_source(runner,reviewed_inputs,monkeypatch):
    bundle,workspace,_=reviewed_inputs;submission(workspace)
    runner.pdf_review.confirm(workspace,case_id='DEV-002')
    def blocked(*a,**kw):raise OSError('synthetic disk write fault')
    monkeypatch.setattr(runner.pdf_review,'open_private_file',blocked)
    monkeypatch.setattr(runner,'fake_client',lambda:pytest.fail('incomplete copy dispatched'))
    directory,report=runner.dry_run(bundle,case_id='DEV-002',pdf_review_workspace=workspace)
    assert report['status']=='FAILED' and report['failed']==3 and report['saved_review']==0
    assert 'synthetic disk write fault' not in (directory/'tasks.jsonl').read_text()
    assert runner.pdf_review.status(workspace)['confirmed']==1

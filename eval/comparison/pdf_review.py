"""Private PDF intake/review checkpoints; never dispatch a model or investigation.

Only explicit reviewer submissions create authoritative invoices. Draft templates
come from actual PDF extraction, never the grader reference invoice. This helper
uses separate application databases and an evaluation-only receipt table.
"""
from __future__ import annotations
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import tempfile

from pydantic import StrictBool
import protocol
from adjudicator.contracts.schemas import ClaimInput, Contract, Id, PDFConfirmationRequest, PolicyDeclarations, Sha256, utcnow
from adjudicator.ingestion.intake import confirm_invoice, load_case, load_draft, submit_claim
from adjudicator.ingestion.pdf import artifact_path, store_upload
from adjudicator.ingestion.private_files import ensure_private_directory, open_private_file
from adjudicator.storage.db import connect, transaction

ROOT=Path(__file__).resolve().parents[2]
RECEIPTS="""CREATE TABLE evaluation_pdf_reviews (
 action_id TEXT PRIMARY KEY, request_hash TEXT NOT NULL, receipt_json TEXT NOT NULL)"""


class ReviewSubmission(Contract):
    reviewer_id: Id
    reviewed_source_pdf: StrictBool
    source_sha256: Sha256
    draft_sha256: Sha256
    confirmation: PDFConfirmationRequest


def _hash(value):return protocol.digest(protocol.canonical(value).encode())


def _rows(bundle):
    metadata=protocol.verify(bundle)
    data=protocol.bundle_file(Path(bundle).resolve(),'inputs.jsonl').read_bytes()
    protocol.require(protocol.digest(data)==metadata['artifacts']['inputs']['sha256'],'input artifact changed before PDF intake')
    return metadata,[json.loads(line) for line in data.decode().splitlines()]


def _workspace(path):
    candidate=Path(path)
    protocol.require(not candidate.is_symlink() and not candidate.is_junction(),'review workspace must not be a link')
    resolved=candidate.resolve();base=protocol.output_root(ROOT).resolve()
    protocol.require(resolved!=base and resolved.is_relative_to(base),'review workspace must be inside private evaluation storage')
    return resolved


def _child(directory,name):
    # Names are finite manifest/case IDs, not model-selected filesystem paths.
    protocol.require('/' not in name and chr(92) not in name and name not in ('.','..'),'invalid review child name')
    path=directory/name
    protocol.require(not path.is_symlink() and not path.is_junction() and path.resolve().parent==directory,'review child must be local')
    return path


def _verify(workspace):
    workspace=_workspace(workspace)
    manifest=protocol.read_json(protocol.bundle_file(workspace,'workspace.json'))
    protocol.require(manifest.get('version')=='pdf-review-v1','unsupported PDF review workspace')
    bundle=_child(protocol.output_root(ROOT).resolve(),manifest['bundle'])
    metadata,rows=_rows(bundle)
    protocol.require(metadata['protocol_hash']==manifest['protocol_hash'],'review protocol changed')
    expected=[r for r in rows if r['pdf'] and (manifest['split']=='all' or r['split']==manifest['split'])]
    protocol.require(manifest['split'] in ('development','core','attack','all'),'invalid review split')
    protocol.require([r['source_case_id'] for r in expected]==[r['source_case_id'] for r in manifest['cases']],'PDF review source set changed')
    for row,entry in zip(expected,manifest['cases']):
        protocol.require(entry['input_hash']==_hash(row) and entry['source_sha256']==row['pdf']['sha256'],'PDF review input binding changed')
    return workspace,manifest,{row['source_case_id']:row for row in expected}


def prepare(bundle,*,split='development'):
    protocol.require(split in ('development','core','attack','all'),'invalid review split')
    metadata,rows=_rows(bundle)
    selected=[r for r in rows if r['pdf'] and (split=='all' or r['split']==split)]
    parent=protocol.output_root(ROOT);ensure_private_directory(parent)
    directory=Path(tempfile.mkdtemp(prefix='pdf-review-',dir=parent));ensure_private_directory(directory)
    manifest={'version':'pdf-review-v1','bundle':Path(bundle).resolve().name,'protocol_hash':metadata['protocol_hash'],
        'split':split,'created_at':utcnow().isoformat(),'cases':[]}
    for row in selected:
        entry={'source_case_id':row['source_case_id'],'split':row['split'],'input_hash':_hash(row),
            'source_sha256':row['pdf']['sha256'],'status':'PREPARATION_FAILED'}
        manifest['cases'].append(entry)
        case_dir=_child(directory,row['source_case_id']);ensure_private_directory(case_dir)
        try:
            source=protocol.source_path(ROOT,row['pdf']['path'],'data/cases/pdf')
            with closing(connect(case_dir/'intake.sqlite3')) as conn, source.open('rb') as stream:
                artifact=store_upload(conn,case_dir/'uploads',row['source_case_id'],stream,10*1024*1024)
                protocol.require(artifact.sha256==entry['source_sha256'],'PDF source changed before intake')
                claim=ClaimInput.model_validate_json(protocol.canonical({**row['claim'],'artifact_id':artifact.artifact_id}))
                declarations=PolicyDeclarations.model_validate_json(protocol.canonical(row['declarations'])) if row['declarations'] else None
                case=submit_claim(conn,case_dir/'uploads',claim,declarations)
                draft=load_draft(conn,case.case_id,case.draft_version)
                conn.execute(RECEIPTS)
                draft_json=draft.model_dump(mode='json')
                entry.update(status='AWAITING_INPUT_CONFIRMATION',artifact_id=artifact.artifact_id,draft_version=draft.draft_version,
                    draft_sha256=_hash(draft_json),expected_case_version=case.version)
                (case_dir/'draft.json').write_text(json.dumps(draft_json,indent=2)+'\n',encoding='utf-8')
                # This editable template is deliberately invalid until a human
                # supplies reviewer identity, attestation and verified invoice facts.
                template={'reviewer_id':'','reviewed_source_pdf':False,'source_sha256':artifact.sha256,
                    'draft_sha256':entry['draft_sha256'],'confirmation':{'action_id':'review-'+case.case_id,
                    'case_id':case.case_id,'artifact_id':artifact.artifact_id,'draft_version':draft.draft_version,
                    'expected_case_version':case.version,'confirmed_invoice':draft.invoice,'discrepancy_note':None}}
                (case_dir/'review.json').write_text(json.dumps(template,indent=2)+'\n',encoding='utf-8')
        except Exception as failure:
            entry['status']='PREPARATION_FAILED';entry['failure_type']=type(failure).__name__
    (directory/'workspace.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    return directory,manifest


def _uploaded_pdf(upload_dir,entry):
    # Re-read a bounded byte snapshot, not a status export or an unbounded file.
    with artifact_path(upload_dir,entry['artifact_id']).open('rb') as file:
        data=file.read(10*1024*1024+1)
    protocol.require(len(data)<=10*1024*1024 and protocol.digest(data)==entry['source_sha256'],'stored PDF changed or exceeds size limit')
    return data


def _bound_case(workspace,manifest,rows,case_id):
    protocol.require(case_id in rows,'case is not a selected PDF review input')
    entry=next(e for e in manifest['cases'] if e['source_case_id']==case_id)
    protocol.require(entry['status']=='AWAITING_INPUT_CONFIRMATION','PDF preparation failed; create a fresh workspace after resolving it')
    directory=_child(workspace,case_id)
    database=protocol.bundle_file(directory,'intake.sqlite3')
    upload_dir=_child(directory,'uploads')
    row=rows[case_id]
    protocol.require(protocol.file_hash(protocol.source_path(ROOT,row['pdf']['path'],'data/cases/pdf'))==entry['source_sha256'],'original PDF changed')
    _uploaded_pdf(upload_dir,entry)
    return entry,database


def _check_intake(conn,entry,row):
    case_id=entry['source_case_id'];case=load_case(conn,case_id)
    draft=load_draft(conn,case_id,entry['draft_version'])
    protocol.require(_hash(draft.model_dump(mode='json'))==entry['draft_sha256'],'saved extraction draft changed')
    protocol.require((case.artifact_id,case.draft_version)==(entry['artifact_id'],entry['draft_version']),'current artifact/draft changed')
    claim,declarations=conn.execute('SELECT claim_json, (SELECT declarations_json FROM declarations WHERE case_id=?) FROM cases WHERE case_id=?',(case_id,case_id)).fetchone()
    actual=ClaimInput.model_validate_json(claim).model_dump(mode='json',exclude_none=True)
    protocol.require(actual.pop('artifact_id',None)==entry['artifact_id'] and case.case_id==case_id and
        case.source_case_id==case_id and case.input_mode=='PDF_UPLOAD','saved case/artifact identity changed')
    artifact=conn.execute('SELECT case_id,sha256 FROM artifacts WHERE artifact_id=?',(entry['artifact_id'],)).fetchone()
    protocol.require(artifact is not None and tuple(artifact)==(case_id,entry['source_sha256']),'artifact metadata changed')
    if case.execution_state=='AWAITING_INPUT_CONFIRMATION':
        protocol.require(case.version==entry['expected_case_version'] and case.confirmed_invoice_version is None,
            'pending case version changed')
    protocol.require(actual==row['claim'] and (json.loads(declarations) if declarations else None)==row['declarations'],'saved input facts changed')
    protocol.require(conn.execute('SELECT COUNT(*) FROM evidence_runs').fetchone()[0]==0,'review intake was used for investigation')
    return case


def confirm(workspace,*,case_id):
    workspace,manifest,rows=_verify(workspace)
    entry,database=_bound_case(workspace,manifest,rows,case_id)
    submission=ReviewSubmission.model_validate_json(protocol.bundle_file(database.parent,'review.json').read_text(encoding='utf-8'))
    protocol.require(submission.reviewed_source_pdf,'explicit human source-PDF review attestation is required')
    req=submission.confirmation
    protocol.require((req.case_id,req.artifact_id,req.draft_version,req.expected_case_version)==
        (case_id,entry['artifact_id'],entry['draft_version'],entry['expected_case_version']),'review request belongs to another case, artifact or draft')
    protocol.require((submission.source_sha256,submission.draft_sha256)==(entry['source_sha256'],entry['draft_sha256']),'review request source/draft binding changed')
    request_hash=_hash(submission.model_dump(mode='json'))
    # Intake confirmation and its evaluation receipt commit together. Nested
    # product transactions use savepoints, so a receipt-write fault undoes both.
    with closing(connect(database)) as conn, transaction(conn):
        _check_intake(conn,entry,rows[case_id])
        prior=conn.execute('SELECT request_hash, receipt_json FROM evaluation_pdf_reviews WHERE action_id=?',(req.action_id,)).fetchone()
        if prior:
            protocol.require(prior[0]==request_hash,'review action was already used with different content')
            receipt=json.loads(prior[1]);_check_receipt(conn,entry,receipt,manifest['protocol_hash'])
            return receipt
        state=confirm_invoice(conn,req)
        receipt={'version':'pdf-confirmation-v1','protocol_hash':manifest['protocol_hash'],'source_case_id':case_id,
            'reviewer_id':submission.reviewer_id,'reviewed_source_pdf':True,'source_sha256':entry['source_sha256'],
            'draft_sha256':entry['draft_sha256'],'artifact_id':req.artifact_id,'draft_version':req.draft_version,
            'confirmed_case_version':state.version,'invoice_version':state.confirmed_invoice_version,'action_id':req.action_id,
            'request_hash':request_hash,'confirmed_invoice':req.confirmed_invoice.model_dump(mode='json'),
            'discrepancy_note':req.discrepancy_note,'confirmed_at':utcnow().isoformat()}
        conn.execute('INSERT INTO evaluation_pdf_reviews VALUES (?,?,?)',(req.action_id,request_hash,protocol.canonical(receipt)))
        _check_receipt(conn,entry,receipt,manifest['protocol_hash'])
        return receipt


def _check_receipt(conn,entry,receipt,protocol_hash):
    # Reconstruct the reviewed request and cross-check both audit journals and
    # the authoritative invoice; a JSON receipt alone never proves confirmation.
    protocol.require(receipt['version']=='pdf-confirmation-v1' and receipt['protocol_hash']==protocol_hash and
        (receipt['source_case_id'],receipt['source_sha256'],receipt['draft_sha256'],receipt['artifact_id'],receipt['draft_version'])==
        (entry['source_case_id'],entry['source_sha256'],entry['draft_sha256'],entry['artifact_id'],entry['draft_version']),
        'review receipt belongs to another protocol, source or draft')
    submission=ReviewSubmission.model_validate_json(protocol.canonical({
        'reviewer_id':receipt['reviewer_id'],'reviewed_source_pdf':receipt['reviewed_source_pdf'],
        'source_sha256':receipt['source_sha256'],'draft_sha256':receipt['draft_sha256'],
        'confirmation':{'action_id':receipt['action_id'],'case_id':entry['source_case_id'],
            'artifact_id':entry['artifact_id'],'draft_version':entry['draft_version'],
            'expected_case_version':entry['expected_case_version'],'confirmed_invoice':receipt['confirmed_invoice'],
            'discrepancy_note':receipt['discrepancy_note']}}))
    protocol.require(submission.reviewed_source_pdf and _hash(submission.model_dump(mode='json'))==receipt['request_hash'],
        'review receipt request content changed')
    audit=conn.execute('SELECT request_hash FROM evaluation_pdf_reviews WHERE action_id=?',(receipt['action_id'],)).fetchone()
    action=conn.execute('SELECT request_hash FROM actions WHERE case_id=? AND action_id=?',(entry['source_case_id'],receipt['action_id'])).fetchone()
    protocol.require(audit is not None and audit[0]==receipt['request_hash'] and action is not None and
        action[0]==protocol.digest(submission.confirmation.model_dump_json().encode()),'review audit/action binding changed')
    case=load_case(conn,entry['source_case_id'])
    protocol.require(case.execution_state=='VALIDATED' and case.version==receipt['confirmed_case_version']
        and case.confirmed_invoice_version==receipt['invoice_version'],'confirmation is stale or intake is no longer validated')
    row=conn.execute('SELECT invoice_json,artifact_id,draft_version,action_id,discrepancy_note FROM confirmed_invoices WHERE case_id=? AND invoice_version=?',
        (case.case_id,receipt['invoice_version'])).fetchone()
    protocol.require(row is not None and json.loads(row[0])==receipt['confirmed_invoice'] and
        tuple(row[1:])==(entry['artifact_id'],entry['draft_version'],receipt['action_id'],receipt['discrepancy_note']),
        'authoritative invoice differs from human review receipt')


def status(workspace):
    workspace,manifest,rows=_verify(workspace);cases=[]
    for entry in manifest['cases']:
        case_id=entry['source_case_id'];summary={'source_case_id':case_id,'status':entry['status']}
        if entry['status']=='PREPARATION_FAILED':summary['failure_type']=entry['failure_type']
        else:
            try:
                _,database=_bound_case(workspace,manifest,rows,case_id)
                with closing(connect(database)) as conn, transaction(conn):
                    # Keep state, receipt and invoice reads in one SQLite snapshot.
                    case=_check_intake(conn,entry,rows[case_id])
                    receipts=conn.execute('SELECT receipt_json FROM evaluation_pdf_reviews').fetchall()
                    if not receipts:
                        protocol.require(case.execution_state=='AWAITING_INPUT_CONFIRMATION','validated PDF has no evaluation review receipt')
                    else:
                        protocol.require(len(receipts)==1,'ambiguous PDF review receipts')
                        receipt=json.loads(receipts[0][0]);_check_receipt(conn,entry,receipt,manifest['protocol_hash'])
                        summary.update(status='CONFIRMED',receipt=receipt)
            except Exception as failure:summary.update(status='INVALID',failure_type=type(failure).__name__)
        cases.append(summary)
    return {'version':'pdf-review-status-v1','protocol_hash':manifest['protocol_hash'],'workflows_executed':0,
        'model_calls':0,'cases':cases,'confirmed':sum(c['status']=='CONFIRMED' for c in cases),
        'pending':sum(c['status']=='AWAITING_INPUT_CONFIRMATION' for c in cases),
        'failed':sum(c['status'] in ('PREPARATION_FAILED','INVALID') for c in cases)}


def verify_for_runner(workspace,*,protocol_hash):
    directory,manifest,_=_verify(workspace)
    protocol.require(manifest['protocol_hash']==protocol_hash,'review workspace belongs to a different runner protocol')
    return directory


def _copy_review_snapshot(workspace,*,row,protocol_hash,destination):
    """Return copied review receipt, or None for a missing/pending confirmation.

    Only a verified intake plan may consume this private helper; the public
    wrapper below remains development-only.
    The source is opened read-only and a read transaction pins the same snapshot
    for checks and backup; no write transaction is held during SQLite backup.
    """
    protocol.require(row['pdf'] is not None,'review snapshot requires a PDF input')
    workspace,manifest,rows=_verify(workspace)
    protocol.require(manifest['protocol_hash']==protocol_hash,'review workspace belongs to a different runner protocol')
    case_id=row['source_case_id']
    if case_id not in rows:return None
    protocol.require(rows[case_id]==row,'review checkpoint input differs from runner input')
    entry,database=_bound_case(workspace,manifest,rows,case_id)
    # A read-only URI also prevents opening a missing/invalid source as a new DB.
    with closing(sqlite3.connect(database.as_uri()+'?mode=ro',uri=True,isolation_level=None)) as source:
        source.execute('BEGIN')
        protocol.require(source.execute('SELECT COUNT(*) FROM cases').fetchone()[0]==1,'review snapshot contains unrelated cases')
        case=_check_intake(source,entry,row)
        receipts=source.execute('SELECT receipt_json FROM evaluation_pdf_reviews').fetchall()
        if not receipts:
            protocol.require(case.execution_state=='AWAITING_INPUT_CONFIRMATION','validated PDF has no evaluation review receipt')
            return None
        protocol.require(len(receipts)==1,'ambiguous PDF review receipts')
        receipt=json.loads(receipts[0][0]);_check_receipt(source,entry,receipt,protocol_hash)
        upload=_uploaded_pdf(_child(database.parent,'uploads'),entry)
        destination=_workspace(destination)
        protocol.require(not destination.exists(),'comparison intake destination already exists')
        ensure_private_directory(destination)
        uploads=_child(destination,'uploads');ensure_private_directory(uploads)
        with os.fdopen(open_private_file(uploads/(entry['artifact_id']+'.pdf')),'wb') as file:file.write(upload)
        with closing(connect(destination/'intake.sqlite3')) as target:
            source.backup(target)
            with transaction(target):
                _check_intake(target,entry,row);_check_receipt(target,entry,receipt,protocol_hash)
        # Validate persisted destination bytes too; successful source reads or
        # writes alone do not prove that the copied artifact still matches.
        _uploaded_pdf(uploads,entry)
        return receipt


def copy_confirmed_intake(workspace,*,row,protocol_hash,destination):
    """Development runner boundary; broader copies require controlled-plan gates."""
    protocol.require(row['split']=='development' and row['pdf'] is not None,'only development PDF snapshots can execute')
    return _copy_review_snapshot(workspace,row=row,protocol_hash=protocol_hash,destination=destination)


def save_status(workspace):
    directory=_workspace(workspace);report=status(directory)
    # Replace the private report atomically. Never follow an existing report link
    # or truncate an unrelated target; concurrent readers see one complete JSON.
    target=_child(directory,'status.json')
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=directory,prefix='.status-',suffix='.tmp',delete=False) as file:
        temporary=Path(file.name)
        try:
            file.write(json.dumps(report,indent=2)+'\n');file.flush();os.fsync(file.fileno())
        except BaseException:
            file.close();temporary.unlink(missing_ok=True);raise
    try:os.replace(temporary,target)
    finally:temporary.unlink(missing_ok=True)
    return target,report


def main():
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='command',required=True)
    p=sub.add_parser('prepare');p.add_argument('bundle',type=Path);p.add_argument('--split',choices=['development','core','attack','all'],default='development')
    for command in ('confirm','status'):
        p=sub.add_parser(command);p.add_argument('workspace',type=Path)
        if command=='confirm':p.add_argument('--case-id',required=True)
    args=parser.parse_args()
    try:
        if args.command=='prepare':
            directory,manifest=prepare(args.bundle,split=args.split)
            output={'status':'REVIEW_WORKSPACE_PREPARED','workspace':str(directory),'pdf_cases':len(manifest['cases']),
                'preparation_failed':sum(e['status']=='PREPARATION_FAILED' for e in manifest['cases'])}
        elif args.command=='confirm':
            receipt=confirm(args.workspace,case_id=args.case_id)
            output={'status':'CONFIRMED','case_id':receipt['source_case_id'],'invoice_version':receipt['invoice_version']}
        else:
            target,report=save_status(args.workspace)
            output={'status':'REVIEW_STATUS_SAVED','report':str(target),**{k:report[k] for k in ('confirmed','pending','failed')}}
        print(json.dumps(output|{'workflows_executed':0,'model_calls':0}))
        return 1 if output.get('preparation_failed',0) or output.get('failed',0) else 0
    except Exception as failure:
        # Intake/validation errors may contain untrusted text; return types only.
        print(json.dumps({'status':'REJECTED','failure_type':type(failure).__name__,'workflows_executed':0,'model_calls':0}))
        return 1

if __name__=='__main__':raise SystemExit(main())

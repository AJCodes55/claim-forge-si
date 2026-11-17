"""Development-only offline harness. No live mode, held-out execution or grading.

Each source gets one validated intake snapshot and one process-local shared
preparation receipt. SQLite backup gives every mode its own mutable database.
PDF sources require verified review snapshots; reference answers never confirm them.
"""
from __future__ import annotations
import argparse
from contextlib import closing
import json
from pathlib import Path
import sys
import tempfile

# This file is invoked directly from its checkout directory; protocol is its
# sibling. It exposes only preparation/verification and performs no dispatch.
import protocol
import pdf_review
from adjudicator.contracts.schemas import ClaimInput,PolicyDeclarations
from adjudicator.ingestion.intake import submit_claim,load_case
from adjudicator.ingestion.private_files import ensure_private_directory
from adjudicator.llm.client import FakeModelClient,ModelReply
from adjudicator.retrieval.policy import load_policy
from adjudicator.storage.db import connect
from adjudicator.storage.ledger import load_packet
from adjudicator.workflows.investigation import investigate_case
from adjudicator.workflows.preparation import prepare_investigation

ROOT=Path(__file__).resolve().parents[2]


def fake_client():
    # Fixed, explicitly fake replies test wiring and code checks, not model skill.
    return FakeModelClient([ModelReply(ok=True,model_id='fake-model',usage={'total_tokens':0},
        content='{"proposed_outcome":"NEEDS_INFORMATION","findings":[],"unresolved_issues":["OFFLINE HARNESS: wiring only; not model-quality evidence."]}') for _ in range(16)])


def dry_run(bundle,*,case_id=None,pdf_review_workspace=None):
    metadata=protocol.verify(bundle)
    # Read each verified artifact into one immutable byte snapshot before parsing;
    # editing a file between protocol verification and dispatch cannot add labels.
    def read_rows(kind):
        data=protocol.bundle_file(Path(bundle).resolve(),protocol.FILES[kind]).read_bytes()
        if protocol.digest(data)!=metadata['artifacts'][kind]['sha256']:
            raise protocol.ProtocolError('verified artifact changed before execution')
        return [json.loads(line) for line in data.decode('utf-8').splitlines()]
    inputs=read_rows('inputs');tasks=read_rows('tasks')
    development=[row for row in inputs if row['split']=='development']
    if case_id is not None:
        if not any(row['source_case_id']==case_id for row in development):raise protocol.ProtocolError('only development case IDs can execute')
        development=[row for row in development if row['source_case_id']==case_id]
    plans={}
    for row in development:
        selected=[task for task in tasks if task['source_case_id']==row['source_case_id'] and task['split']=='development' and task['repetition']==1]
        if len(selected)!=3 or {task['mode'] for task in selected}!=set(protocol.MODES):
            raise protocol.ProtocolError('development mode plan is incomplete')
        plans[row['source_case_id']]=selected
    if pdf_review_workspace is not None:
        pdf_review_workspace=pdf_review.verify_for_runner(pdf_review_workspace,protocol_hash=metadata['protocol_hash'])
    parent=protocol.output_root(ROOT);ensure_private_directory(parent)
    directory=Path(tempfile.mkdtemp(prefix='dry-run-',dir=parent));ensure_private_directory(directory)
    index=load_policy(ROOT/'configs/policy_manifest.json')
    records=[];sources=[]
    events=directory/'tasks.jsonl'
    def record(value):
        with events.open('a',encoding='utf-8') as file:file.write(protocol.canonical(value)+'\n')
        if value['status']!='STARTED':records.append(value)
    for row in development:
        selected=plans[row['source_case_id']]
        source_dir=directory/row['source_case_id']
        review_receipt=None
        if row['pdf']:
            try:
                if pdf_review_workspace is not None:
                    review_receipt=pdf_review.copy_confirmed_intake(pdf_review_workspace,row=row,
                        protocol_hash=metadata['protocol_hash'],destination=source_dir)
                if review_receipt is None:
                    for task in selected:record({'task_id':task['task_id'],'source_case_id':row['source_case_id'],'mode':task['mode'],
                        'status':'BLOCKED','reason':'PDF_REVIEW_REQUIRED','model_calls':0})
                    continue
            except Exception as failure:
                for task in selected:record({'task_id':task['task_id'],'source_case_id':row['source_case_id'],'mode':task['mode'],
                    'status':'FAILED','failure_type':type(failure).__name__,'model_calls':0})
                continue
        else:ensure_private_directory(source_dir)
        try:
            with closing(connect(source_dir/'intake.sqlite3')) as source:
                if review_receipt is not None:case=load_case(source,row['source_case_id'])
                else:
                    claim=ClaimInput.model_validate_json(protocol.canonical(row['claim']))
                    declaration=PolicyDeclarations.model_validate_json(protocol.canonical(row['declarations'])) if row['declarations'] else None
                    case=submit_claim(source,source_dir/'uploads',claim,declaration)
                prepared=prepare_investigation(source,case_id=case.case_id,expected_case_version=case.version,index=index)
                shared=prepared.packet_json
                group={'source_case_id':case.case_id,'packet_hash':json.loads(shared)['packet_hash'],
                    'shared_preparation_active_ms':prepared.active_ms,'actual_shared_preparation_operations':2,
                    'allocated_preparation_operations_per_mode':2}
                if review_receipt is not None:
                    group['review_checkpoint']={'workspace':pdf_review_workspace.name,
                        'receipt_hash':protocol.digest(protocol.canonical(review_receipt).encode()),
                        **{key:review_receipt[key] for key in ('source_sha256','draft_sha256','artifact_id','draft_version','invoice_version','action_id','request_hash')}}
                sources.append(group)
                for task in selected:
                    task_dir=source_dir/task['task_id'];ensure_private_directory(task_dir)
                    record({'task_id':task['task_id'],'source_case_id':case.case_id,'mode':task['mode'],'status':'STARTED'})
                    try:
                        with closing(connect(task_dir/'run.sqlite3')) as isolated:
                            source.backup(isolated)
                            result=investigate_case(isolated,case_id=case.case_id,run_id=task['task_id'],expected_case_version=case.version,
                                client_factory=fake_client,index=index,workflow_mode=task['mode'],weather_mode='REPLAYED',shared_preparation=prepared,
                                **metadata['limits'])
                            # Byte-identical canonical packet also preserves timestamp,
                            # private masking context and original source lineage.
                            actual=load_packet(isolated,case_id=case.case_id,run_id=task['task_id']).model_dump_json()
                            if actual!=shared:raise protocol.ProtocolError('mode changed the shared initial packet')
                            (task_dir/'result.json').write_text(result.model_dump_json(indent=2)+'\n',encoding='utf-8')
                            record({'task_id':task['task_id'],'source_case_id':case.case_id,'mode':task['mode'],'status':'SAVED_REVIEW',
                                'packet_hash':result.packet_hash,'triage_outcome':result.triage_outcome.value,'model':'fake-model',
                                'weather_mode':'REPLAYED','counters':result.counters.model_dump(mode='json')})
                    except Exception as failure:
                        record({'task_id':task['task_id'],'source_case_id':case.case_id,'mode':task['mode'],'status':'FAILED','failure_type':type(failure).__name__})
                if load_case(source,case.case_id).execution_state!='VALIDATED' or source.execute('SELECT COUNT(*) FROM evidence_runs').fetchone()[0]:
                    raise protocol.ProtocolError('source intake snapshot was modified by a mode')
        except Exception as failure:
            completed={value['task_id'] for value in records}
            for task in selected:
                if task['task_id'] not in completed:
                    record({'task_id':task['task_id'],'source_case_id':row['source_case_id'],'mode':task['mode'],'status':'FAILED','failure_type':type(failure).__name__})
            # A post-mode integrity failure remains explicit even if every task
            # already saved a result; never turn that group into a clean PASS.
            if all(task['task_id'] in completed for task in selected):
                sources.append({'source_case_id':row['source_case_id'],'integrity_failure':type(failure).__name__})
    report={'report_version':'comparison-development-v1','session_id':directory.name,'status':'OFFLINE_DEVELOPMENT_CHECKED',
        'protocol_hash':metadata['protocol_hash'],'build_revision':metadata['build_revision'],
        'offline':True,'model':'fake-model','weather_mode':'REPLAYED','quality_metrics':False,
        'planned':len(development)*3,'saved_review':sum(r['status']=='SAVED_REVIEW' for r in records),
        'blocked':sum(r['status']=='BLOCKED' for r in records),'failed':sum(r['status']=='FAILED' for r in records),
        'pdf_review_workspace':pdf_review_workspace.name if pdf_review_workspace is not None else None,
        'source_groups':sources,'limitations':['No accuracy/grounding/latency/cost claims from fake replies.',
        'PDF cases require actual human confirmation; reference invoices were not loaded.',
        'No core/attack, live model, repetition or automatic recovery dispatch is supported.',
        'A new invocation creates a separate debugging session; it does not resume uncertain calls.']}
    if report['failed'] or any('integrity_failure' in group for group in sources):report['status']='FAILED'
    (directory/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    return directory,report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['dry-run'])
    parser.add_argument('bundle',type=Path)
    parser.add_argument('--case-id',help='optional development case only')
    parser.add_argument('--pdf-review-workspace',type=Path,help='optional same-protocol source-bound human PDF reviews')
    args=parser.parse_args()
    try:
        directory,report=dry_run(args.bundle,case_id=args.case_id,pdf_review_workspace=args.pdf_review_workspace)
        print(json.dumps({key:report[key] for key in ('status','planned','saved_review','blocked','failed','quality_metrics')}|{'report':str(directory/'report.json')}))
        return 1 if report['status']=='FAILED' else 0
    except (protocol.ProtocolError,ValueError,KeyError,OSError) as failure:
        print(json.dumps({'status':'REJECTED' if isinstance(failure,protocol.ProtocolError) else 'INCOMPLETE_UNKNOWN',
            'reason':str(failure) if isinstance(failure,protocol.ProtocolError) else 'unexpected local failure; retain private artifacts',
            'workflows_executed':0 if isinstance(failure,protocol.ProtocolError) else None,'model':'fake-model'}))
        return 1

if __name__=='__main__':raise SystemExit(main())

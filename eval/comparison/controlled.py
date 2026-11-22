"""Freeze approved inputs, execute once through the course client, export offline.

No command bypasses PDF review, committed provenance, operator plan approval or
session reservations. Recovery fences future calls and exports; it never replays.
"""
from __future__ import annotations
import argparse
from contextlib import closing
import hashlib
import json
import math
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import time
from typing import Literal

from pydantic import Field
import protocol
import pdf_review
from adjudicator.contracts.schemas import Contract,Id,Sha256,ArtifactId,ClaimInput,PolicyDeclarations
from adjudicator.evaluation.results import Manifest,PlannedTask,ResultRecord,VERSION,canonical,validate_bundle
from adjudicator.evaluation.session import SessionClient,SessionJournal
from adjudicator.ingestion.intake import submit_claim,load_case
from adjudicator.ingestion.private_files import ensure_private_directory,open_private_file
from adjudicator.llm.client import OpenAICompatibleClient
from adjudicator.retrieval.policy import load_policy
from adjudicator.settings import Settings
from adjudicator.storage.db import connect,transaction
from adjudicator.storage.execution import load_execution,list_calls
from adjudicator.storage.exports import export_evidence
from adjudicator.storage.ledger import load_result,load_packet
from adjudicator.storage.traces import export_trace
from adjudicator.tools.weather import replay_scenario
from adjudicator.workflows.preparation import inputs,prepare_investigation
from adjudicator.workflows.investigation import investigate_case

ROOT=Path(__file__).resolve().parents[2]
MODEL='@30875-fall26-openai/gpt-5-nano'
BASE_URL='https://api.portkey.ai/v1'

class Snapshot(Contract):
    source_case_id: Id
    source_row_sha256: Sha256
    input_binding: Sha256
    source_input_hash: Sha256
    sqlite_sha256: Sha256
    review_receipt_hash: Sha256 | None
    artifact_id: ArtifactId | None
    upload_sha256: Sha256 | None

class FrozenPlan(Contract):
    version: Literal['controlled-plan-v1']
    protocol_bundle: Id
    protocol_hash: Sha256
    manifest_sha256: Sha256
    selection: Literal['development','evaluation']
    include_repeats: bool=Field(strict=True)
    max_model_calls: int=Field(strict=True,gt=0,le=10000)
    max_reserved_output_tokens: int=Field(strict=True,gt=0,le=1000000000)
    sources: list[Snapshot]=Field(min_length=1,max_length=57)


def _hash(value):return protocol.digest(canonical(value).encode())

def _write(directory,name,data):
    """Atomic owned artifact replacement; never follow a destination link."""
    target=pdf_review._child(directory,name)
    with tempfile.NamedTemporaryFile(dir=directory,prefix='.export-',delete=False) as file:
        tmp=Path(file.name)
        try:file.write(data);file.flush();os.fsync(file.fileno())
        except BaseException:file.close();tmp.unlink(missing_ok=True);raise
    try:os.replace(tmp,target)
    finally:tmp.unlink(missing_ok=True)


def _committed(metadata):
    paths=sorted(set(metadata['code_hashes'])|set(metadata['source_hashes']))
    tracked=subprocess.run(['git','ls-files','--error-unmatch','--',*paths],cwd=ROOT,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    clean=subprocess.run(['git','diff','--quiet','HEAD','--',*paths],cwd=ROOT)
    protocol.require(tracked.returncode==0 and clean.returncode==0,'freeze requires committed current code and pinned sources')


def _read_protocol(bundle, *, continuation=False):
    metadata=protocol.verify_for_continuation(bundle) if continuation else protocol.verify(bundle)
    rows={}
    for kind in ('inputs','tasks'):
        data=protocol.bundle_file(Path(bundle).resolve(),protocol.FILES[kind]).read_bytes()
        protocol.require(protocol.digest(data)==metadata['artifacts'][kind]['sha256'],'protocol artifact changed')
        rows[kind]=[json.loads(line) for line in data.decode().splitlines()]
    return metadata,rows


def readiness(bundle,*,selection='development',pdf_workspace=None,include_repeats=False):
    metadata,rows=_read_protocol(bundle)
    protocol.require(selection in ('development','evaluation'),'invalid selection')
    try:_committed(metadata);committed=True
    except ValueError:committed=False
    selected=[r for r in rows['inputs'] if (r['split']=='development')==(selection=='development')]
    reviews={}
    if pdf_workspace is not None:
        pdf_review.verify_for_runner(pdf_workspace,protocol_hash=metadata['protocol_hash'])
        reviews={r['source_case_id']:r['status'] for r in pdf_review.status(pdf_workspace)['cases']}
    needed=[r['source_case_id'] for r in selected if r['pdf'] and reviews.get(r['source_case_id'])!='CONFIRMED']
    ids={r['source_case_id'] for r in selected}
    tasks=[t for t in rows['tasks'] if t['source_case_id'] in ids and (include_repeats or t['repetition']==1)]
    return {'status':'READINESS_ONLY','selection':selection,'committed_build':committed,
        'planned_sources':len(selected),'planned_tasks':len(tasks),'pdf_reviews_required':needed,
        'ready_to_freeze':committed and not needed,'operator_quota_and_plan_approval_required':True,
        'model_calls':0,'workflows_executed':0}


def freeze(bundle,*,selection='development',case_id=None,include_repeats=False,pdf_workspace=None,max_model_calls,max_reserved_output_tokens):
    metadata,rows=_read_protocol(bundle);_committed(metadata)
    protocol.require(type(max_model_calls) is int and 0<max_model_calls<=10000 and type(max_reserved_output_tokens) is int and 0<max_reserved_output_tokens<=1000000000,'invalid session allowance')
    protocol.require(selection in ('development','evaluation'),'invalid selection')
    protocol.require(selection=='development' or case_id is None,'held-out evaluation must retain its complete preregistered cohort')
    protocol.require(not include_repeats or selection=='evaluation','repeats belong to evaluation only')
    selected=[row for row in rows['inputs'] if (row['split']=='development')==(selection=='development') and (case_id is None or row['source_case_id']==case_id)]
    protocol.require(bool(selected),'no matching source cases')
    if pdf_workspace is not None:pdf_workspace=pdf_review.verify_for_runner(pdf_workspace,protocol_hash=metadata['protocol_hash'])
    parent=protocol.output_root(ROOT);ensure_private_directory(parent)
    directory=Path(tempfile.mkdtemp(prefix='execution-',dir=parent));ensure_private_directory(directory)
    intakes=directory/'intakes';ensure_private_directory(intakes)
    snapshots=[];tasks=[]
    selected_ids={r['source_case_id'] for r in selected}
    planned=[t for t in rows['tasks'] if t['source_case_id'] in selected_ids and (include_repeats or t['repetition']==1)]
    for row in selected:
        source_dir=intakes/row['source_case_id'];receipt=None
        if row['pdf']:
            protocol.require(pdf_workspace is not None,'PDF human-review workspace is required')
            receipt=pdf_review._copy_review_snapshot(pdf_workspace,row=row,protocol_hash=metadata['protocol_hash'],destination=source_dir)
            protocol.require(receipt is not None,'actual PDF human confirmation is required before freeze')
        else:
            ensure_private_directory(source_dir)
            with closing(connect(source_dir/'intake.sqlite3')) as source:
                submit_claim(source,source_dir/'uploads',ClaimInput.model_validate_json(canonical(row['claim'])),
                    PolicyDeclarations.model_validate_json(canonical(row['declarations'])) if row['declarations'] else None)
        with closing(sqlite3.connect((source_dir/'intake.sqlite3').as_uri()+'?mode=ro',uri=True,isolation_level=None)) as source:
            binding=inputs(source,row['source_case_id'])[-1]
        receipt_hash=_hash(receipt) if receipt is not None else None
        authoritative=_hash({'input_binding':binding,'review_receipt_hash':receipt_hash,'source_controls':row['source_controls']})
        snapshot=Snapshot(source_case_id=row['source_case_id'],source_row_sha256=protocol.digest((canonical(row)+'\n').encode()),input_binding=binding,source_input_hash=authoritative,
            sqlite_sha256=protocol.file_hash(source_dir/'intake.sqlite3'),review_receipt_hash=receipt_hash,
            artifact_id=receipt['artifact_id'] if receipt else None,upload_sha256=receipt['source_sha256'] if receipt else None)
        snapshots.append(snapshot)
        _write(source_dir,'source.json',(canonical(row)+'\n').encode())
        for task in planned:
            if task['source_case_id']==row['source_case_id']:
                tasks.append(PlannedTask(task_id=task['task_id'],source_case_id=row['source_case_id'],split=row['split'],mode=task['mode'],
                    input_mode=row['claim']['input_mode'],repetition=task['repetition'],parent_case_id=task['parent_case_id'],
                    initial_packet_group=task['initial_packet_group'],source_input_hash=authoritative))
    manifest=Manifest(contract_version=VERSION,run_set_id=directory.name,protocol_hash=metadata['protocol_hash'],
        build_revision=metadata['build_revision'],dataset_version=metadata['datasets']['core']['dataset_version'],
        policy_id=selected[0]['claim']['policy_id'],policy_version=selected[0]['claim']['policy_version'],
        policy_hash=metadata['source_hashes']['data/policies/ho3_sample_policy_v1.pdf'],execution_profile='COURSE_LIVE',
        configured_model_id=MODEL,weather_mode='REPLAYED',tasks=tasks)
    manifest_bytes=(canonical(manifest.model_dump(mode='json'))+'\n').encode();_write(directory,'manifest.json',manifest_bytes)
    plan=FrozenPlan(version='controlled-plan-v1',protocol_bundle=Path(bundle).resolve().name,protocol_hash=metadata['protocol_hash'],
        manifest_sha256=protocol.digest(manifest_bytes),selection=selection,include_repeats=include_repeats,
        max_model_calls=max_model_calls,max_reserved_output_tokens=max_reserved_output_tokens,sources=snapshots)
    _write(directory,'plan.json',(canonical(plan.model_dump(mode='json'))+'\n').encode())
    os.close(open_private_file(directory/'session.sqlite3'))
    journal=SessionJournal(directory/'session.sqlite3',max_calls=plan.max_model_calls,max_reserved_output=plan.max_reserved_output_tokens)
    journal.initialize([t.task_id for t in manifest.tasks])
    return directory,protocol.file_hash(directory/'plan.json')


def verify_plan(directory,approved_hash,*,continuation=False):
    directory=pdf_review._workspace(directory)
    data=protocol.bundle_file(directory,'plan.json').read_bytes()
    protocol.require(protocol.digest(data)==approved_hash,'explicit approved plan hash does not match')
    plan=FrozenPlan.model_validate_json(data)
    bundle=pdf_review._child(protocol.output_root(ROOT).resolve(),plan.protocol_bundle)
    metadata,rows=(_read_protocol(bundle,continuation=True) if continuation else _read_protocol(bundle));_committed(metadata)
    protocol.require(plan.protocol_hash==metadata['protocol_hash'],'frozen protocol changed')
    raw=protocol.bundle_file(directory,'manifest.json').read_bytes()
    protocol.require(protocol.digest(raw)==plan.manifest_sha256,'frozen task manifest changed')
    manifest=Manifest.model_validate_json(raw)
    protocol.require(manifest.run_set_id==directory.name and manifest.protocol_hash==plan.protocol_hash and
        manifest.build_revision==metadata['build_revision'] and manifest.execution_profile=='COURSE_LIVE' and
        manifest.configured_model_id==MODEL and manifest.weather_mode=='REPLAYED','manifest provenance changed')
    expected=[r for r in rows['inputs'] if (r['split']=='development')==(plan.selection=='development')]
    sources={r['source_case_id']:r for r in expected}
    protocol.require(len(plan.sources)==len({s.source_case_id for s in plan.sources}),'duplicate source snapshots')
    ids={s.source_case_id for s in plan.sources}
    if plan.selection=='evaluation':protocol.require(ids==set(sources),'held-out cohort was reduced')
    expected_tasks=[t for t in rows['tasks'] if t['source_case_id'] in ids and (plan.include_repeats or t['repetition']==1)]
    protocol.require({t.task_id for t in manifest.tasks}=={t['task_id'] for t in expected_tasks},'planned task set changed')
    by_id={t['task_id']:t for t in expected_tasks}
    for snap in plan.sources:
        protocol.require(snap.source_case_id in sources,'snapshot is outside selected source cohort')
        source_dir=pdf_review._child(pdf_review._child(directory,'intakes'),snap.source_case_id)
        raw_source=protocol.bundle_file(source_dir,'source.json').read_bytes()
        protocol.require(protocol.digest(raw_source)==snap.source_row_sha256,'frozen source bytes changed')
        row=json.loads(raw_source)
        protocol.require(row==sources[snap.source_case_id],'frozen source input or controls changed')
        db=protocol.bundle_file(source_dir,'intake.sqlite3')
        protocol.require(protocol.file_hash(db)==snap.sqlite_sha256,'frozen intake bytes changed')
        with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True,isolation_level=None)) as source:
            claim,invoice,_,declarations,_,binding=inputs(source,snap.source_case_id)
            protocol.require(binding==snap.input_binding,'authoritative input binding changed')
            claim_view=claim.model_dump(mode='json',exclude_none=True);claim_view.pop('artifact_id',None)
            protocol.require(claim_view==row['claim'] and (declarations.model_dump(mode='json') if declarations else None)==row['declarations'],
                'frozen intake facts differ from protocol source')
            if not row['pdf']:protocol.require(invoice==claim.invoice,'structured invoice differs from protocol input')
            protocol.require((snap.review_receipt_hash is not None)==bool(row['pdf']) and (snap.artifact_id is not None)==bool(row['pdf'])
                and (snap.upload_sha256 is not None)==bool(row['pdf']),'snapshot PDF lineage is inconsistent')
            if row['pdf']:protocol.require(snap.upload_sha256==row['pdf']['sha256'],'snapshot PDF differs from original source')
            protocol.require(source.execute('SELECT COUNT(*) FROM evidence_runs').fetchone()[0]==0,'frozen intake was executed')
            if row['pdf']:
                receipt_rows=source.execute('SELECT receipt_json FROM evaluation_pdf_reviews').fetchall()
                protocol.require(len(receipt_rows)==1 and _hash(json.loads(receipt_rows[0][0]))==snap.review_receipt_hash,'review receipt changed')
                receipt=json.loads(receipt_rows[0][0]);draft=source.execute('SELECT draft_json FROM invoice_drafts WHERE draft_version=?',(receipt['draft_version'],)).fetchone()
                entry={'source_case_id':snap.source_case_id,'artifact_id':snap.artifact_id,'source_sha256':snap.upload_sha256,
                    'draft_sha256':_hash(json.loads(draft[0])),'draft_version':receipt['draft_version'],'expected_case_version':receipt['confirmed_case_version']-1}
                pdf_review._check_receipt(source,entry,receipt,manifest.protocol_hash)
                pdf_review._uploaded_pdf(pdf_review._child(source_dir,'uploads'),entry)
        binding=_hash({'input_binding':snap.input_binding,'review_receipt_hash':snap.review_receipt_hash,'source_controls':row['source_controls']})
        protocol.require(binding==snap.source_input_hash,'approved input projection changed')
        for task in manifest.tasks:
            if task.source_case_id!=snap.source_case_id:continue
            planned=by_id[task.task_id]
            protocol.require((task.split,task.mode.value,task.repetition,task.parent_case_id,task.initial_packet_group,task.source_input_hash,task.input_mode)==
                (row['split'],planned['mode'],planned['repetition'],planned['parent_case_id'],planned['initial_packet_group'],binding,row['claim']['input_mode']),
                'manifest task identity changed')
    return directory,plan,manifest,metadata


def _journal(directory,plan):
    protocol.bundle_file(directory,'session.sqlite3')
    journal=SessionJournal(directory/'session.sqlite3',max_calls=plan.max_model_calls,max_reserved_output=plan.max_reserved_output_tokens)
    manifest=Manifest.model_validate_json(protocol.bundle_file(directory,'manifest.json').read_bytes())
    _,calls,tasks=journal.state()
    protocol.require({r[0] for r in tasks}=={t.task_id for t in manifest.tasks} and all(c[1] in {t.task_id for t in manifest.tasks} for c in calls),'session task journal differs from frozen plan')
    return journal


def _course_client(settings):
    return OpenAICompatibleClient(settings.course_llm_base_url,settings.course_llm_api_key.get_secret_value(),MODEL,reasoning_effort='low')


def _live_settings():
    settings=Settings();settings.require_live_model()
    protocol.require(settings.app_profile=='live' and settings.course_llm_model==MODEL and settings.course_llm_reasoning_effort=='low'
        and settings.course_llm_base_url.rstrip('/')==BASE_URL,'course model/gateway/reasoning differs from approved configuration')
    return settings


def execute(directory,*,approved_plan_sha256):
    directory,plan,manifest,metadata=verify_plan(directory,approved_plan_sha256)
    settings=_live_settings()
    journal=_journal(directory,plan);journal.claim(approved_plan_sha256)
    _run_tasks(directory,directory/'intakes',plan.sources,manifest.tasks,metadata,journal,settings)
    return export_results(directory,approved_plan_sha256=approved_plan_sha256)


def _run_tasks(directory,intakes,snapshots,planned,metadata,journal,settings,*,prepare=None):
    """Dispatch only the claimed segment's task list from sealed source inputs."""
    prepare=prepare or prepare_investigation
    try:
        index=load_policy(ROOT/'configs/policy_manifest.json')
        runs=directory/'runs';ensure_private_directory(runs)
        for snap in snapshots:
            tasks=[t for t in planned if t.source_case_id==snap.source_case_id]
            if not tasks:continue
            if not journal.available():break
            source_dir=intakes/snap.source_case_id
            raw_source=protocol.bundle_file(source_dir,'source.json').read_bytes()
            protocol.require(protocol.digest(raw_source)==snap.source_row_sha256,'source controls changed before dispatch')
            row=json.loads(raw_source)
            setup_started=time.monotonic()
            with closing(sqlite3.connect((source_dir/'intake.sqlite3').as_uri()+'?mode=ro',uri=True,isolation_level=None)) as source:
                source.execute('BEGIN')
                protocol.require(inputs(source,snap.source_case_id)[-1]==snap.input_binding,'source changed before preparation')
                case=load_case(source,snap.source_case_id)
                try:prepared=prepare(source,case_id=case.case_id,expected_case_version=case.version,index=index)
                except Exception:
                    for task in tasks:journal.task(task.task_id,'FAILED','PREPARATION_FAILED',math.ceil((time.monotonic()-setup_started)*1000))
                    continue
                setup_ms=max(0,math.ceil((time.monotonic()-setup_started)*1000)-prepared.active_ms)
                journal.shared_setup(snap.source_case_id,prepared.active_ms,setup_ms)
                for task in tasks:
                    if not journal.available():break
                    task_dir=runs/task.task_id;ensure_private_directory(task_dir)
                    journal.task(task.task_id,'STARTED',setup_ms=setup_ms)
                    clients=[];task_setup_ms=setup_ms
                    def factory():
                        client=SessionClient(_course_client(settings),journal,task.task_id);clients.append(client);return client
                    try:
                        clone_started=time.monotonic()
                        with closing(connect(task_dir/'run.sqlite3')) as target:
                            source.backup(target)
                            task_setup_ms=setup_ms+math.ceil((time.monotonic()-clone_started)*1000)
                            with replay_scenario(fixture_key=row['source_controls']['fixture_key'],fault=row['source_controls']['weather_fault']):
                                result=investigate_case(target,case_id=case.case_id,run_id=task.task_id,expected_case_version=case.version,
                                    client_factory=factory,index=index,workflow_mode=task.mode,weather_mode='REPLAYED',shared_preparation=prepared,**metadata['limits'])
                            protocol.require(load_packet(target,case_id=case.case_id,run_id=task.task_id).model_dump_json()==prepared.packet_json,'initial packet identity changed')
                        journal.task(task.task_id,'SAVED_RESULT',setup_ms=task_setup_ms)
                    except Exception:
                        journal.task(task.task_id,'FAILED','EXECUTION_FAILED',task_setup_ms)
                    finally:
                        for client in clients:client.close()
        journal.finish()
    except BaseException:
        journal.halt();raise


def _tokens(calls,total=None):
    known=[c[4] for c in calls if c[2]=='KNOWN']
    if total is not None:return {'state':'KNOWN','total_tokens':total,'reported_tokens_lower_bound':total}
    return {'state':'PARTIAL' if known else 'UNKNOWN','total_tokens':None,'reported_tokens_lower_bound':sum(known) if known else None}


def export_results(directory,*,approved_plan_sha256,acknowledge_interruption=False):
    directory,plan,manifest,_=verify_plan(directory,approved_plan_sha256)
    journal=_journal(directory,plan)
    protocol.require(journal.approval()==approved_plan_sha256,'session approval does not match original claimed plan')
    if acknowledge_interruption:journal.halt()
    return _export(directory,plan,manifest,journal)


def _export(directory,plan,manifest,journal,*,inherited=None,prior_summary=None,manifest_sha256=None):
    inherited=inherited or {}
    prior_summary=prior_summary or {}
    manifest_sha256=manifest_sha256 or plan.manifest_sha256
    phase,calls,task_rows=journal.state()
    protocol.require(phase in ('FINISHED','HALTED'),'execution is not finalized; explicitly acknowledge interruption to fence and export without replay')
    # Hold only the controller write lock while finalizing immutable local files;
    # no model/tool call occurs during export, including recovery exports.
    with closing(journal._open()) as control,transaction(control):
        control.execute('CREATE TABLE IF NOT EXISTS final_export (id INTEGER PRIMARY KEY,records_hash TEXT NOT NULL,summary_json TEXT NOT NULL)')
        prior=control.execute('SELECT records_hash,summary_json FROM final_export WHERE id=1').fetchone()
        if prior:
            protocol.require(protocol.file_hash(protocol.bundle_file(directory,'task_results.jsonl'))==prior[0],'finalized terminal export changed')
            validate_bundle(directory,require_complete=True,expected_manifest_sha256=manifest_sha256)
            protocol.require(protocol.bundle_file(directory,'session_summary.json').read_bytes()==(canonical(json.loads(prior[1]))+'\n').encode(),'finalized session summary changed')
            return json.loads(prior[1])
        statuses={r[0]:r for r in task_rows};snapshots={s.source_case_id:s for s in plan.sources};records=[]
        artifacts=directory/'artifacts';ensure_private_directory(artifacts)
        for task in manifest.tasks:
            if task.task_id in inherited:
                records.append(inherited[task.task_id])
                continue
            _,status,code,setup_ms=statuses[task.task_id]
            task_calls=[c for c in calls if c[1]==task.task_id]
            base={'contract_version':VERSION,'run_set_id':manifest.run_set_id,'protocol_hash':manifest.protocol_hash,
                'build_revision':manifest.build_revision,'task':task.model_dump(mode='json'),'status':'BLOCKED','run_id':None,'packet_hash':None,
                'prediction':None,'reason_code':'SESSION_INTERRUPTED' if phase=='HALTED' else 'SESSION_USAGE_UNCERTAIN' if any(c[2]!='KNOWN' for c in calls) else 'SESSION_ALLOWANCE_EXHAUSTED','diagnostic_codes':[],
                'counters':{'model_calls':0,'tool_attempts':0,'replans':0,'tokens':_tokens([],0)},
                'timing':{'active_ms':0,'setup_ms':setup_ms,'human_wait_ms':None,'wall_ms':None},
                'result_artifact':None,'evidence_artifact':None,'trace_artifact':None,'review_receipt_hash':snapshots[task.source_case_id].review_receipt_hash}
            if status!='PENDING':
                base.update(status='INTERRUPTED_UNKNOWN' if status=='STARTED' else 'FAILED',run_id=task.task_id,reason_code='SESSION_INTERRUPTED' if status=='STARTED' else code or 'EXECUTION_FAILED')
                base['counters']={'model_calls':None,'tool_attempts':None,'replans':None,'tokens':_tokens(task_calls)}
                base['timing']['active_ms']=None
                if code=='PREPARATION_FAILED':
                    base['run_id']=None
                    base['counters']={'model_calls':0,'tool_attempts':None,'replans':0,'tokens':_tokens([],0)}
                db=directory/'runs'/task.task_id/'run.sqlite3'
                if db.is_file():
                    db=protocol.bundle_file(pdf_review._child(pdf_review._child(directory,'runs'),task.task_id),'run.sqlite3')
                    with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True,isolation_level=None)) as conn:
                        try:
                            execution=load_execution(conn,case_id=task.source_case_id,run_id=task.task_id)
                            base['packet_hash']=execution.packet_hash
                            if status!='SAVED_RESULT':
                                base['counters'].update(model_calls=execution.budget.counters.model_calls,tool_attempts=execution.budget.counters.tool_attempts,replans=execution.budget.counters.replans)
                                base['timing']['active_ms']=execution.budget.counters.active_ms
                                base['diagnostic_codes'].append('PARTIAL_CHECKPOINT')
                            if status=='SAVED_RESULT':
                                result=load_result(conn,case_id=task.source_case_id,run_id=task.task_id)
                                protocol.require(execution.status=='REVIEW' and load_case(conn,task.source_case_id).execution_state=='AWAITING_REVIEW','saved result is outside completed human review gate')
                                folder=artifacts/task.task_id;ensure_private_directory(folder)
                                def save(name,value):
                                    data=(canonical(value)+'\n').encode();_write(folder,name,data)
                                    return {'path':f'artifacts/{task.task_id}/{name}','sha256':protocol.digest(data)}
                                base.update(status='SAVED_RESULT',prediction=result.triage_outcome.value,reason_code=None,
                                    result_artifact=save('result.json',result.model_dump(mode='json')),
                                    counters={'model_calls':result.counters.model_calls,'tool_attempts':result.counters.tool_attempts,'replans':result.counters.replans,
                                        'tokens':_tokens(task_calls,result.counters.tokens_used)})
                                base['timing']['active_ms']=result.counters.active_ms
                                for kind,producer in [('evidence',export_evidence),('trace',export_trace)]:
                                    try:base[kind+'_artifact']=save(kind+'.json',producer(conn,case_id=task.source_case_id,run_id=task.task_id))
                                    except Exception:base['diagnostic_codes'].append(kind.upper()+'_EXPORT_UNAVAILABLE')
                                if result.validation_errors:base['diagnostic_codes'].append('RESULT_LIMITATIONS_RECORDED')
                        except Exception:
                            # Never lose a planned task because its DB/result is
                            # corrupt or incomplete; do not invent partial usage.
                            base.update(status='INVALID_OUTPUT' if status=='SAVED_RESULT' else base['status'],prediction=None,result_artifact=None,
                                reason_code='SAVED_STATE_INVALID')
            records.append(ResultRecord.model_validate_json(canonical(base)))
        data=''.join(canonical(r.model_dump(mode='json'))+'\n' for r in records).encode();_write(directory,'task_results.jsonl',data)
        summary=validate_bundle(directory,require_complete=True,expected_manifest_sha256=manifest_sha256)
        summary.update(session_phase=phase,network_reservations=prior_summary.get('network_reservations',0)+len(calls),
            reserved_output_tokens=prior_summary.get('reserved_output_tokens',0)+sum(c[3] for c in calls),
            unknown_network_calls=prior_summary.get('unknown_network_calls',0)+sum(c[2]!='KNOWN' for c in calls),
            max_model_calls=plan.max_model_calls,max_reserved_output_tokens=plan.max_reserved_output_tokens)
        previous_setup=prior_summary.get('shared_preparation',[])
        prepared_ids={s['source_case_id'] for s in previous_setup}
        summary['shared_preparation']=[*previous_setup,*[{'source_case_id':s[0],'actual_preparation_ms':s[1],
            'actual_preparation_operations':2,'allocated_preparation_operations_per_task':2,
            'source_setup_ms_outside_active':s[2]} for s in journal.setup_records() if s[0] not in prepared_ids]]
        summary['setup_scope']='Per-source overhead outside preparation plus per-task DB clone. Freeze, global preflight, export and human wait are excluded.'
        _write(directory,'session_summary.json',(canonical(summary)+'\n').encode())
        control.execute('INSERT INTO final_export VALUES (1,?,?)',(protocol.digest(data),canonical(summary)))
        return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__);subs=parser.add_subparsers(dest='command',required=True)
    inspect=subs.add_parser('inspect');inspect.add_argument('bundle',type=Path);inspect.add_argument('--selection',choices=['development','evaluation'],default='development')
    inspect.add_argument('--pdf-workspace',type=Path);inspect.add_argument('--include-repeats',action='store_true')
    p=subs.add_parser('freeze');p.add_argument('bundle',type=Path);p.add_argument('--selection',choices=['development','evaluation'],default='development')
    p.add_argument('--case-id');p.add_argument('--include-repeats',action='store_true');p.add_argument('--pdf-workspace',type=Path)
    p.add_argument('--max-model-calls',type=int,required=True);p.add_argument('--max-reserved-output-tokens',type=int,required=True)
    for command in ('execute','export'):
        p=subs.add_parser(command);p.add_argument('directory',type=Path);p.add_argument('--approved-plan-sha256',required=True)
        if command=='export':p.add_argument('--acknowledge-interruption',action='store_true')
    args=parser.parse_args()
    try:
        if args.command=='inspect':output=readiness(args.bundle,selection=args.selection,pdf_workspace=args.pdf_workspace,include_repeats=args.include_repeats)
        elif args.command=='freeze':
            directory,digest=freeze(args.bundle,selection=args.selection,case_id=args.case_id,include_repeats=args.include_repeats,
                pdf_workspace=args.pdf_workspace,max_model_calls=args.max_model_calls,max_reserved_output_tokens=args.max_reserved_output_tokens)
            output={'status':'FROZEN_AWAITING_OPERATOR_APPROVAL','directory':str(directory),'plan_sha256':digest,'model_calls':0,'max_model_calls':args.max_model_calls,
                'max_reserved_output_tokens':args.max_reserved_output_tokens,
                'planned_tasks':len(Manifest.model_validate_json(protocol.bundle_file(directory,'manifest.json').read_bytes()).tasks)}
        elif args.command=='execute':output=execute(args.directory,approved_plan_sha256=args.approved_plan_sha256)
        else:output=export_results(args.directory,approved_plan_sha256=args.approved_plan_sha256,acknowledge_interruption=args.acknowledge_interruption)
        print(json.dumps(output));return 0
    except Exception as failure:
        print(json.dumps({'status':'REJECTED_OR_INTERRUPTED','failure_type':type(failure).__name__,
            'instruction':'Inspect private journal; do not replay. Export-only recovery may be required.'}));return 1

if __name__=='__main__':raise SystemExit(main())

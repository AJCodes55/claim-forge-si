"""Controlled executor tests: synthetic development inputs, mocked HTTP only."""
import importlib.util
import json
from pathlib import Path
import sqlite3
import sys

import httpx
import pytest

from adjudicator.llm.client import OpenAICompatibleClient
from adjudicator.settings import Settings
from adjudicator.evaluation.results import validate_bundle

ROOT=Path(__file__).resolve().parents[1]
DIRECTORY=ROOT/'eval/comparison'

@pytest.fixture
def controlled(monkeypatch):
    monkeypatch.syspath_prepend(str(DIRECTORY))
    spec=importlib.util.spec_from_file_location('controlled_fixture',DIRECTORY/'controlled.py')
    module=importlib.util.module_from_spec(spec);monkeypatch.setitem(sys.modules,spec.name,module);spec.loader.exec_module(module)
    # Production freeze must be committed. These in-memory regression changes
    # cannot make real requests and are not approved live evaluation evidence.
    module._production_committed=module._committed
    monkeypatch.setattr(module,'_committed',lambda metadata:None)
    monkeypatch.setattr(module,'Settings',lambda:Settings(_env_file=None,app_profile='live',course_llm_api_key='SYNTHETIC-TEST-ONLY'))
    return module

@pytest.fixture
def plan(controlled):
    bundle=controlled.protocol.prepare()
    directory,digest=controlled.freeze(bundle,case_id='DEV-001',max_model_calls=100,max_reserved_output_tokens=2000000)
    return directory,digest


def transport(controlled,monkeypatch,*,unknown=False,interrupted=False):
    calls=[]
    def handler(request):
        body=json.loads(request.content);calls.append(body)
        assert body['model']==controlled.MODEL and body['reasoning_effort']=='low'
        assert body['max_completion_tokens']>0
        if interrupted:raise KeyboardInterrupt('synthetic process interruption')
        return httpx.Response(200,json={'model':controlled.MODEL,'choices':[{'message':{'content':json.dumps({
            'proposed_outcome':'NEEDS_INFORMATION','findings':[],'unresolved_issues':['Mocked controlled regression only.']})}}],
            **({} if unknown else {'usage':{'total_tokens':100,'prompt_tokens':50,'completion_tokens':50}})})
    clients=[]
    def client(settings):
        http=httpx.Client(transport=httpx.MockTransport(handler));clients.append(http)
        return OpenAICompatibleClient(controlled.BASE_URL,'SYNTHETIC-TEST-ONLY',controlled.MODEL,http=http,reasoning_effort='low')
    monkeypatch.setattr(controlled,'_course_client',client)
    return calls,clients


def test_mocked_course_adapter_runs_three_modes_and_exports_contract(controlled,plan,monkeypatch):
    directory,digest=plan;calls,clients=transport(controlled,monkeypatch)
    try:
        summary=controlled.execute(directory,approved_plan_sha256=digest)
        assert summary['planned']==summary['terminal']==3
        assert summary['status_counts']=={'SAVED_RESULT':3}
        assert summary['network_reservations']==len(calls)>0 and summary['unknown_network_calls']==0
        assert summary['quality_input_structure_valid'] is False # development is not held-out quality
        assert validate_bundle(directory,require_complete=True)['terminal']==3
        records=[json.loads(line) for line in (directory/'task_results.jsonl').read_text().splitlines()]
        assert len({r['packet_hash'] for r in records})==1
        assert all(r['result_artifact'] and r['evidence_artifact'] and r['trace_artifact'] for r in records)
        assert controlled.export_results(directory,approved_plan_sha256=digest)==summary
        before=len(calls)
        with pytest.raises(ValueError,match='consumed'):controlled.execute(directory,approved_plan_sha256=digest)
        assert len(calls)==before
        with sqlite3.connect(directory/'intakes/DEV-001/intake.sqlite3') as conn:
            assert conn.execute('SELECT COUNT(*) FROM evidence_runs').fetchone()[0]==0
    finally:
        for client in clients:client.close()


def test_wrong_approval_rejects_before_settings_or_client(controlled,plan,monkeypatch):
    directory,_=plan
    monkeypatch.setattr(controlled,'Settings',lambda:pytest.fail('unapproved settings read'))
    with pytest.raises(ValueError,match='approved plan hash'):controlled.execute(directory,approved_plan_sha256='0'*64)


def test_input_or_manifest_drift_rejects_before_client(controlled,plan,monkeypatch):
    directory,digest=plan
    path=directory/'intakes/DEV-001/source.json';data=json.loads(path.read_text());data['claim']['narrative']='Changed synthetic source.';path.write_text(json.dumps(data))
    monkeypatch.setattr(controlled,'Settings',lambda:pytest.fail('changed source dispatch'))
    with pytest.raises(ValueError,match='source (input|bytes)'):controlled.execute(directory,approved_plan_sha256=digest)


def test_pdf_confirmation_is_required_without_grader_invoice_substitution(controlled):
    bundle=controlled.protocol.prepare()
    with pytest.raises(ValueError,match='human-review workspace'):
        controlled.freeze(bundle,case_id='DEV-002',max_model_calls=100,max_reserved_output_tokens=100000)


def test_unknown_usage_stops_future_network_calls_and_keeps_denominator(controlled,plan,monkeypatch):
    directory,digest=plan;calls,clients=transport(controlled,monkeypatch,unknown=True)
    try:
        summary=controlled.execute(directory,approved_plan_sha256=digest)
        assert len(calls)==summary['network_reservations']==1
        assert summary['unknown_network_calls']==1
        assert summary['status_counts']=={'BLOCKED':2,'SAVED_RESULT':1}
        records=[json.loads(line) for line in (directory/'task_results.jsonl').read_text().splitlines()]
        assert records[0]['counters']['tokens']['state']=='UNKNOWN'
    finally:
        for client in clients:client.close()


def test_global_output_and_call_ceiling_is_reserved_before_http(controlled,monkeypatch):
    bundle=controlled.protocol.prepare()
    directory,digest=controlled.freeze(bundle,case_id='DEV-001',max_model_calls=1,max_reserved_output_tokens=64)
    calls,clients=transport(controlled,monkeypatch)
    try:
        summary=controlled.execute(directory,approved_plan_sha256=digest)
        assert len(calls)==1 and calls[0]['max_completion_tokens']==64
        assert summary['reserved_output_tokens']==64 and summary['status_counts']['BLOCKED']==2
    finally:
        for client in clients:client.close()


def test_interruption_exports_without_replaying_pending_model_call(controlled,plan,monkeypatch):
    directory,digest=plan;calls,clients=transport(controlled,monkeypatch,interrupted=True)
    try:
        with pytest.raises(KeyboardInterrupt):controlled.execute(directory,approved_plan_sha256=digest)
        assert len(calls)==1
        summary=controlled.export_results(directory,approved_plan_sha256=digest,acknowledge_interruption=True)
        assert summary['status_counts']=={'BLOCKED':2,'INTERRUPTED_UNKNOWN':1}
        assert summary['unknown_network_calls']==1 and len(calls)==1
        with pytest.raises(ValueError,match='consumed'):controlled.execute(directory,approved_plan_sha256=digest)
        assert len(calls)==1
    finally:
        for client in clients:client.close()


def test_preparation_failure_exports_all_failed_modes_without_network(controlled,plan,monkeypatch):
    directory,digest=plan
    def broken(*a,**kw):raise ValueError('synthetic unsupported input')
    monkeypatch.setattr(controlled,'prepare_investigation',broken)
    monkeypatch.setattr(controlled,'_course_client',lambda *a:pytest.fail('preparation failed but network client created'))
    summary=controlled.execute(directory,approved_plan_sha256=digest)
    assert summary['status_counts']=={'FAILED':3} and summary['network_reservations']==0
    rows=[json.loads(line) for line in (directory/'task_results.jsonl').read_text().splitlines()]
    assert all(r['reason_code']=='PREPARATION_FAILED' and r['counters']['model_calls']==0 for r in rows)
    assert 'synthetic unsupported input' not in (directory/'task_results.jsonl').read_text()


def test_finalized_export_drift_rejects_without_network_replay(controlled,plan,monkeypatch):
    directory,digest=plan;calls,clients=transport(controlled,monkeypatch)
    try:
        controlled.execute(directory,approved_plan_sha256=digest);before=len(calls)
        (directory/'session_summary.json').write_text('{}')
        with pytest.raises(ValueError,match='summary changed'):controlled.export_results(directory,approved_plan_sha256=digest)
        assert len(calls)==before
    finally:
        for client in clients:client.close()


def test_controlled_pdf_uses_actual_verified_test_receipt_and_exports_lineage(controlled,monkeypatch):
    from test_comparison_pdf_review import submission
    bundle=controlled.protocol.prepare();workspace,_=controlled.pdf_review.prepare(bundle)
    submission(workspace);receipt=controlled.pdf_review.confirm(workspace,case_id='DEV-002')
    directory,digest=controlled.freeze(bundle,case_id='DEV-002',pdf_workspace=workspace,max_model_calls=100,max_reserved_output_tokens=2000000)
    calls,clients=transport(controlled,monkeypatch)
    try:
        summary=controlled.execute(directory,approved_plan_sha256=digest)
        assert summary['status_counts']=={'SAVED_RESULT':3}
        records=[json.loads(line) for line in (directory/'task_results.jsonl').read_text().splitlines()]
        assert all(r['review_receipt_hash']==controlled._hash(receipt) for r in records)
        assert controlled.pdf_review.status(workspace)['confirmed']==1
    finally:
        for client in clients:client.close()


def test_partial_failures_preserve_checkpoint_counters(controlled,plan,monkeypatch):
    directory,digest=plan
    class Broken:
        model_id=controlled.MODEL
        def complete(self,*a,**kw):raise RuntimeError('synthetic sensitive diagnostic')
        def close(self):pass
    monkeypatch.setattr(controlled,'_course_client',lambda settings:Broken())
    summary=controlled.execute(directory,approved_plan_sha256=digest)
    rows=[json.loads(line) for line in (directory/'task_results.jsonl').read_text().splitlines()]
    assert summary['status_counts']=={'BLOCKED':2,'FAILED':1}
    assert rows[0]['counters']['model_calls']==1 and rows[0]['counters']['tool_attempts']>=2
    assert 'PARTIAL_CHECKPOINT' in rows[0]['diagnostic_codes']
    assert 'synthetic sensitive diagnostic' not in (directory/'task_results.jsonl').read_text()


def test_bad_gateway_or_profile_rejects_before_claim_or_http(controlled,plan,monkeypatch):
    directory,digest=plan
    monkeypatch.setattr(controlled,'Settings',lambda:Settings(_env_file=None,app_profile='live',course_llm_api_key='SYNTHETIC',course_llm_base_url='https://unexpected.invalid/v1'))
    monkeypatch.setattr(controlled,'_course_client',lambda *a:pytest.fail('unexpected gateway dispatch'))
    with pytest.raises(ValueError,match='configuration'):controlled.execute(directory,approved_plan_sha256=digest)
    _,config,_,_=controlled.verify_plan(directory,digest)
    assert controlled._journal(directory,config).state()[0]=='PREPARED'


def test_dirty_build_is_rejected_by_real_commit_guard(controlled,monkeypatch):
    def dirty(metadata):raise ValueError('commit required')
    monkeypatch.setattr(controlled,'_committed',dirty)
    bundle=controlled.protocol.prepare()
    with pytest.raises(ValueError,match='commit required'):controlled.freeze(bundle,case_id='DEV-001',max_model_calls=3,max_reserved_output_tokens=100000)


def test_heldout_subset_cannot_reduce_the_preregistered_cohort(controlled):
    bundle=controlled.protocol.prepare()
    with pytest.raises(ValueError,match='complete preregistered cohort'):
        controlled.freeze(bundle,selection='evaluation',case_id='CORE-01',max_model_calls=3,max_reserved_output_tokens=100000)


def test_replay_timeout_control_is_applied_to_both_nonbaseline_modes(controlled,monkeypatch):
    # Authored timeout cases are held out. Inject the same finite control into
    # a development row in memory; never edit frozen data or execute its cases.
    real=controlled._read_protocol
    def scenario(bundle):
        metadata,rows=real(bundle)
        for row in rows['inputs']:
            if row['source_case_id']=='DEV-001':row['source_controls']['weather_fault']='TIMEOUT'
        return metadata,rows
    monkeypatch.setattr(controlled,'_read_protocol',scenario)
    bundle=controlled.protocol.prepare()
    directory,digest=controlled.freeze(bundle,case_id='DEV-001',max_model_calls=100,max_reserved_output_tokens=2000000)
    calls,clients=transport(controlled,monkeypatch)
    try:
        controlled.execute(directory,approved_plan_sha256=digest)
        for database in (directory/'runs').glob('*/run.sqlite3'):
            with sqlite3.connect(database) as conn:
                result=json.loads(conn.execute('SELECT result_json FROM evidence_runs').fetchone()[0])
                if result['workflow_mode']!='ONE_PASS_BASELINE':assert result['weather']['status']=='TIMEOUT'
    finally:
        for client in clients:client.close()


def test_input_preparation_failure_does_not_abandon_other_sources(controlled,monkeypatch):
    real_rows=controlled._read_protocol
    def two_sources(bundle):
        metadata,rows=real_rows(bundle)
        rows['inputs']=[r for r in rows['inputs'] if r['source_case_id'] in ('DEV-001','DEV-003')]
        return metadata,rows
    monkeypatch.setattr(controlled,'_read_protocol',two_sources)
    real_prepare=controlled.prepare_investigation
    def partial(conn,**kw):
        if kw['case_id']=='DEV-001':raise ValueError('synthetic preparation failure')
        return real_prepare(conn,**kw)
    monkeypatch.setattr(controlled,'prepare_investigation',partial)
    bundle=controlled.protocol.prepare()
    directory,digest=controlled.freeze(bundle,max_model_calls=100,max_reserved_output_tokens=2000000)
    calls,clients=transport(controlled,monkeypatch)
    try:
        result=controlled.execute(directory,approved_plan_sha256=digest)
        assert result['planned']==6 and result['status_counts']=={'FAILED':3,'SAVED_RESULT':3}
        assert len(result['shared_preparation'])==1 and result['shared_preparation'][0]['source_case_id']=='DEV-003'
    finally:
        for client in clients:client.close()


def test_readiness_reports_holdout_metadata_without_any_dispatch(controlled,monkeypatch):
    bundle=controlled.protocol.prepare()
    monkeypatch.setattr(controlled,'Settings',lambda:pytest.fail('readiness read credentials'))
    report=controlled.readiness(bundle,selection='evaluation')
    assert report['planned_sources']==45 and report['planned_tasks']==135
    assert len(report['pdf_reviews_required'])==8 and report['ready_to_freeze'] is False
    assert report['model_calls']==report['workflows_executed']==0
    repeats=controlled.readiness(bundle,selection='evaluation',include_repeats=True)
    assert repeats['planned_tasks']==153


@pytest.mark.parametrize('codes',[(0,0),(1,0),(0,1)])
def test_commit_guard_checks_tracked_paths_and_clean_content(controlled,monkeypatch,codes):
    from types import SimpleNamespace
    invocations=[]
    def git(args,**kwargs):
        invocations.append(args);return SimpleNamespace(returncode=codes[len(invocations)-1])
    monkeypatch.setattr(controlled.subprocess,'run',git)
    metadata={'code_hashes':{'src/one.py':'0'*64},'source_hashes':{'docs/source.md':'1'*64}}
    if codes==(0,0):controlled._production_committed(metadata)
    else:
        with pytest.raises(ValueError,match='committed'):controlled._production_committed(metadata)
    assert all('src/one.py' in args and 'docs/source.md' in args for args in invocations)


def test_even_rehashed_plan_cannot_change_preregistered_source_facts(controlled,plan,monkeypatch):
    directory,_=plan
    db=directory/'intakes/DEV-001/intake.sqlite3'
    with sqlite3.connect(db) as conn:
        claim=json.loads(conn.execute('SELECT claim_json FROM cases').fetchone()[0]);claim['narrative']='SYNTHETIC: Changed facts after seeing source data.'
        conn.execute('UPDATE cases SET claim_json=?',(json.dumps(claim),))
    with sqlite3.connect(db) as conn:binding=controlled.inputs(conn,'DEV-001')[-1]
    plan_data=json.loads((directory/'plan.json').read_text());snapshot=plan_data['sources'][0]
    snapshot['input_binding']=binding;snapshot['sqlite_sha256']=controlled.protocol.file_hash(db)
    row=json.loads((directory/'intakes/DEV-001/source.json').read_text())
    source_hash=controlled._hash({'input_binding':binding,'review_receipt_hash':None,'source_controls':row['source_controls']})
    snapshot['source_input_hash']=source_hash
    manifest=json.loads((directory/'manifest.json').read_text())
    for task in manifest['tasks']:task['source_input_hash']=source_hash
    (directory/'manifest.json').write_bytes((controlled.canonical(manifest)+'\n').encode())
    plan_data['manifest_sha256']=controlled.protocol.file_hash(directory/'manifest.json')
    (directory/'plan.json').write_bytes((controlled.canonical(plan_data)+'\n').encode())
    new_hash=controlled.protocol.file_hash(directory/'plan.json')
    monkeypatch.setattr(controlled,'Settings',lambda:pytest.fail('modified held-input facts reached credentials'))
    with pytest.raises(ValueError,match='protocol source'):controlled.execute(directory,approved_plan_sha256=new_hash)

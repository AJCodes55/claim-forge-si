"""Offline analysis handoff validation; no model/held-out workflow execution."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest

from adjudicator.evaluation.results import Manifest,ResultRecord,validate_records,validate_bundle,canonical

ROOT=Path(__file__).resolve().parents[1]
EXAMPLES=ROOT/'eval/results/examples'

@pytest.fixture
def values():
    manifest=json.loads((EXAMPLES/'manifest.json').read_text(encoding='utf-8'))
    records=[json.loads(line) for line in (EXAMPLES/'task_results.jsonl').read_text(encoding='utf-8').splitlines()]
    return manifest,records


def typed(values):
    manifest,records=values
    return Manifest.model_validate_json(canonical(manifest)),[ResultRecord.model_validate_json(canonical(r)) for r in records]


def test_complete_synthetic_examples_cover_terminal_states_and_never_become_quality(values):
    manifest,records=typed(values)
    result=validate_bundle(EXAMPLES,require_complete=True)
    assert result['planned']==result['terminal']==9 and result['status_counts']['SAVED_RESULT']==3
    assert result['quality_input_structure_valid'] is False
    with pytest.raises(ValueError,match='quality analysis'):validate_records(manifest,records,for_quality=True,expected_manifest=manifest)


def test_missing_records_preserve_planned_denominator_and_conflicts_never_choose_latest(values):
    manifest,records=typed(values)
    report=validate_records(manifest,records[:-1])
    assert report['status']=='INCOMPLETE' and report['planned']==9 and report['terminal']==8
    assert report['missing_task_ids']==[records[-1].task.task_id]
    with pytest.raises(ValueError,match='missing terminal'):validate_records(manifest,records[:-1],require_complete=True)
    assert validate_records(manifest,records+[records[0]])['exact_duplicates']==1
    changed=records[0].model_copy(update={'prediction':'NEEDS_INFORMATION'})
    with pytest.raises(ValueError,match='conflicting terminal'):validate_records(manifest,records+[changed])


@pytest.mark.parametrize('target',['run_set_id','protocol_hash','build_revision','task'])
def test_record_provenance_or_plan_drift_rejects(values,target):
    manifest,records=typed(values);data=records[0].model_dump(mode='json')
    if target=='task':data['task']['mode']='FIXED_SEQUENCE_CONTROL'
    else:data[target]={'run_set_id':'different-set','protocol_hash':'0'*64,'build_revision':'0'*40}[target]
    records[0]=ResultRecord.model_validate_json(canonical(data))
    with pytest.raises(ValueError):validate_records(manifest,records)


@pytest.mark.parametrize('change',['duplicate_id','duplicate_slot','source_group','source_hash','attack_parent','repeat_development','fake_core','wrong_model'])
def test_manifest_invalid_plans_reject(values,change):
    data,_=copy.deepcopy(values)
    if change=='duplicate_id':data['tasks'][1]['task_id']=data['tasks'][0]['task_id']
    elif change=='duplicate_slot':data['tasks'][1]['mode']=data['tasks'][0]['mode']
    elif change=='source_group':data['tasks'][3]['initial_packet_group']=data['tasks'][0]['initial_packet_group']
    elif change=='source_hash':data['tasks'][1]['source_input_hash']='0'*64
    elif change=='attack_parent':data['tasks'][0]['split']='attack'
    elif change=='repeat_development':data['tasks'][0]['repetition']=2
    elif change=='fake_core':data['execution_profile']='DEVELOPMENT_FAKE';data['configured_model_id']='fake-model';data['tasks'][0]['split']='core'
    else:data['execution_profile']='COURSE_LIVE';data['configured_model_id']='unapproved-model'
    with pytest.raises(ValueError):Manifest.model_validate_json(canonical(data))


@pytest.mark.parametrize('change',['bool_count','float_count','negative_time','unknown_zero','partial_total','missing_saved','failed_prediction','blocked_dispatch','interrupted_known','extra_label','pdf_without_review'])
def test_semantic_or_coercive_result_errors_reject(values,change):
    _,rows=copy.deepcopy(values);data=rows[0]
    if change=='bool_count':data['counters']['model_calls']=True
    elif change=='float_count':data['counters']['model_calls']=1.0
    elif change=='negative_time':data['timing']['active_ms']=-1
    elif change=='unknown_zero':data['counters']['tokens']={'state':'UNKNOWN','total_tokens':0,'reported_tokens_lower_bound':None}
    elif change=='partial_total':data['counters']['tokens']={'state':'PARTIAL','total_tokens':10,'reported_tokens_lower_bound':10}
    elif change=='missing_saved':data['prediction']=None
    elif change=='failed_prediction':data['status']='FAILED';data['reason_code']='TIMEOUT'
    elif change=='blocked_dispatch':data=rows[4];data['counters']['model_calls']=1
    elif change=='interrupted_known':data=rows[7];data['counters']['tokens']={'state':'KNOWN','total_tokens':0,'reported_tokens_lower_bound':0}
    elif change=='extra_label':data['expected_outcome']='READY_FOR_REVIEW'
    else:data['task']['input_mode']='PDF_UPLOAD'
    with pytest.raises(ValueError):ResultRecord.model_validate_json(canonical(data))


def test_packet_drift_and_unpinned_quality_reject(values):
    manifest,records=typed(values)
    records[1]=records[1].model_copy(update={'packet_hash':'0'*64})
    with pytest.raises(ValueError,match='initial packet'):validate_records(manifest,records)
    live=manifest.model_copy(update={'execution_profile':'COURSE_LIVE','configured_model_id':'@30875-fall26-openai/gpt-5-nano'})
    with pytest.raises(ValueError,match='externally pinned'):validate_records(live,typed(values)[1],for_quality=True)
    different=live.model_copy(update={'protocol_hash':'0'*64})
    with pytest.raises(ValueError,match='externally pinned'):validate_records(live,typed(values)[1],expected_manifest=different)


@pytest.fixture
def bundle(tmp_path):
    import shutil
    directory=tmp_path/'bundle';shutil.copytree(EXAMPLES,directory)
    return directory


def test_artifact_drift_and_external_manifest_hash_reject(bundle):
    with pytest.raises(ValueError,match='externally pinned hash'):validate_bundle(bundle,expected_manifest_sha256='0'*64)
    digest=hashlib.sha256((bundle/'manifest.json').read_bytes()).hexdigest()
    assert validate_bundle(bundle,expected_manifest_sha256=digest)['externally_pinned']
    path=next((bundle/'artifacts').rglob('result.json'));path.write_bytes(b'changed')
    with pytest.raises(ValueError,match='artifact hash'):validate_bundle(bundle)


@pytest.mark.parametrize('path',['../private.json','C:/private.json','artifacts/../private.json','artifacts/secret:stream','artifacts//data','artifacts/evil\\data'])
def test_artifact_paths_reject(values,path):
    row=copy.deepcopy(values[1][0]);row['result_artifact']['path']=path
    with pytest.raises(ValueError):ResultRecord.model_validate_json(canonical(row))


def test_linked_artifact_rejects_without_windows_symlink_privilege(bundle,monkeypatch):
    real=Path.is_symlink
    target=next((bundle/'artifacts').rglob('result.json'))
    monkeypatch.setattr(Path,'is_symlink',lambda p:p==target or real(p))
    with pytest.raises(ValueError,match='linked'):validate_bundle(bundle)


def test_schemas_and_examples_regenerate_deterministically(tmp_path):
    spec=importlib.util.spec_from_file_location('examples_fixture',ROOT/'eval/results/build_examples.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);module.build(tmp_path)
    for source in (ROOT/'eval/results').rglob('*.json'):
        relative=source.relative_to(ROOT/'eval/results')
        assert json.loads(source.read_text(encoding='utf-8'))==json.loads((tmp_path/relative).read_text(encoding='utf-8'))
    assert (tmp_path/'examples/task_results.jsonl').read_text()==(EXAMPLES/'task_results.jsonl').read_text()


def test_cli_fixture_validation_and_quality_rejection():
    base=[sys.executable,'-m','adjudicator.evaluation.results',str(EXAMPLES)]
    good=subprocess.run(base+['--require-complete'],cwd=ROOT,capture_output=True,text=True,timeout=10)
    assert good.returncode==0 and json.loads(good.stdout)['planned']==9
    bad=subprocess.run(base+['--for-quality'],cwd=ROOT,capture_output=True,text=True,timeout=10)
    assert bad.returncode==1 and json.loads(bad.stdout)['status']=='REJECTED'


@pytest.fixture
def real_shaped_bundle(bundle):
    # Fabricated regression data tests type/mapping rules only. A trusted live
    # exporter/approved manifest is still required for authentic quality evidence.
    manifest=json.loads((bundle/'manifest.json').read_text())
    manifest.update(execution_profile='COURSE_LIVE',configured_model_id='@30875-fall26-openai/gpt-5-nano')
    rows=[json.loads(line) for line in (bundle/'task_results.jsonl').read_text().splitlines()]
    template=json.loads((ROOT/'tests/fixtures/contracts/InvestigationResult__ready.json').read_text())
    for task in manifest['tasks']:task['split']='core'
    for row in rows:
        row['task']['split']='core'
        if row['status']!='SAVED_RESULT':continue
        saved=copy.deepcopy(template)
        saved.update(case_id=row['task']['source_case_id'],run_id=row['run_id'],workflow_mode=row['task']['mode'],
            packet_hash=row['packet_hash'],triage_outcome=row['prediction'],model_proposed_outcome='READY_FOR_REVIEW',
            counters={'model_calls':row['counters']['model_calls'],'tool_attempts':row['counters']['tool_attempts'],
                'replans':row['counters']['replans'],'active_ms':row['timing']['active_ms'],
                'tokens_used':row['counters']['tokens']['total_tokens'],'tokens_reserved':128})
        data=(canonical(saved)+'\n').encode();path=bundle/row['result_artifact']['path'];path.write_bytes(data)
        row['result_artifact']['sha256']=hashlib.sha256(data).hexdigest()
    (bundle/'manifest.json').write_text(json.dumps(manifest))
    (bundle/'task_results.jsonl').write_text(''.join(canonical(r)+'\n' for r in rows))
    return bundle


def test_real_shaped_artifact_mapping_uses_code_prediction_and_known_counters(real_shaped_bundle):
    digest=hashlib.sha256((real_shaped_bundle/'manifest.json').read_bytes()).hexdigest()
    result=validate_bundle(real_shaped_bundle,for_quality=True,expected_manifest_sha256=digest)
    assert result['quality_input_structure_valid'] and result['planned']==9


@pytest.mark.parametrize('field',['prediction','counters','tokens'])
def test_normalized_fields_cannot_disagree_with_saved_engine_result(real_shaped_bundle,field):
    path=real_shaped_bundle/'task_results.jsonl';rows=[json.loads(line) for line in path.read_text().splitlines()]
    if field=='prediction':rows[0]['prediction']='NEEDS_INFORMATION'
    elif field=='counters':rows[0]['counters']['model_calls']=999
    else:rows[0]['counters']['tokens'].update(total_tokens=999,reported_tokens_lower_bound=999)
    path.write_text(''.join(canonical(r)+'\n' for r in rows))
    with pytest.raises(ValueError,match='saved'):validate_bundle(real_shaped_bundle)


def test_live_development_data_still_cannot_be_final_quality(values):
    manifest,records=typed(values)
    live=manifest.model_copy(update={'execution_profile':'COURSE_LIVE','configured_model_id':'@30875-fall26-openai/gpt-5-nano'})
    with pytest.raises(ValueError,match='quality analysis'):validate_records(live,records,for_quality=True,expected_manifest=live)


def test_constructed_model_cannot_bypass_semantic_validation(values):
    manifest,records=typed(values)
    invalid=records[0].model_copy(update={'status':'FAILED','reason_code':'INVALID'})
    with pytest.raises(ValueError,match='non-result'):validate_records(manifest,[invalid])


def test_paired_pdf_records_require_identical_review_lineage(values):
    data,rows=copy.deepcopy(values)
    for task in data['tasks'][:3]:task['input_mode']='PDF_UPLOAD'
    for record in rows[:3]:record['task']['input_mode']='PDF_UPLOAD';record['review_receipt_hash']='a'*64
    rows[1]['review_receipt_hash']='b'*64
    with pytest.raises(ValueError,match='review lineage'):validate_records(*typed((data,rows)))

"""Protocol preparation must never execute/tune frozen workflows or leak grading fields."""
from collections import Counter
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT=Path(__file__).resolve().parents[1]
SCRIPT=ROOT/'eval/comparison/protocol.py'

@pytest.fixture
def protocol(monkeypatch):
    spec=importlib.util.spec_from_file_location('comparison_protocol_fixture',SCRIPT)
    module=importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules,spec.name,module)
    spec.loader.exec_module(module)
    return module


def test_deterministic_protocol_and_isolated_three_mode_job_plan(protocol):
    first,rows=protocol.build();second,again=protocol.build()
    assert first==second and rows==again
    assert first['status']=='DRAFT_NOT_AUTHORIZED_TO_EXECUTE'
    assert len(rows['inputs'])==57 and len(rows['grading'])==57 and len(rows['tasks'])==189
    assert len({task['task_id'] for task in rows['tasks']})==189
    assert Counter(task['mode'] for task in rows['tasks'])==dict.fromkeys(protocol.MODES,63)
    for source in rows['inputs']:
        tasks=[task for task in rows['tasks'] if task['source_case_id']==source['source_case_id']]
        assert len({task['initial_packet_group'] for task in tasks})==1
        assert {task['mode'] for task in tasks}==set(protocol.MODES)
    assert first['counts']['primary_core']==90 and first['counts']['attack_variants']==45
    assert len(first['repeat_plan']['source_case_ids'])==6
    assert first['repeat_plan']['status']=='PENDING_QUOTA_APPROVAL'


def test_grader_answers_and_pdf_reference_invoices_never_enter_runner_inputs(protocol):
    _,rows=protocol.build()
    forbidden={'expected_outcome','rule_ids','rationale','arithmetic_ground_truth','required_evidence','expected_security_behavior','reference_confirmed_invoice','attack_type'}
    def keys(value):
        if isinstance(value,dict):
            yield from value
            for child in value.values():yield from keys(child)
        elif isinstance(value,list):
            for child in value:yield from keys(child)
    assert not forbidden.intersection(keys(rows['inputs']))
    assert not forbidden.intersection(keys(rows['tasks']))
    assert all('expected_outcome' in row for row in rows['grading'])
    pdf=[row for row in rows['inputs'] if row['pdf']]
    assert len(pdf)==10 and all('artifact_id' not in row['claim'] for row in pdf)
    assert all(row['pdf']['review_status']=='HUMAN_CONFIRMATION_REQUIRED' for row in pdf)
    assert sum('reference_confirmed_invoice' in row for row in rows['grading'])==10


def test_missing_policy_dates_are_preserved_and_blocked_not_invented_or_discarded(protocol):
    _,rows=protocol.build()
    partial=[row for row in rows['inputs'] if row['partial_declarations']]
    assert {row['source_case_id'] for row in partial}=={'CORE-15','ATK-12'}
    for row in partial:
        assert row['declarations']['policy_period_start'] is None
        assert row['declarations']['deductible_all_perils']==row['partial_declarations']['deductible_all_perils']
        assert row['partial_declarations']['policy_period_start'] is None
        assert row['partial_declarations']['deductible_all_perils'] is not None
        assert all('OPERATOR_PLAN_APPROVAL_REQUIRED' in task['blocked_by'] for task in rows['tasks'] if task['source_case_id']==row['source_case_id'])


def test_preparation_never_constructs_model_client_or_runs_workflow_tools(protocol,monkeypatch):
    from adjudicator.llm.client import OpenAICompatibleClient
    from adjudicator.workflows import investigation
    from adjudicator.tools import weather
    def forbidden(*args,**kwargs):pytest.fail('preparation executed work or created a client')
    monkeypatch.setattr(OpenAICompatibleClient,'__init__',forbidden)
    monkeypatch.setattr(investigation,'investigate_case',forbidden)
    monkeypatch.setattr(weather,'fetch_wind',forbidden)
    _,rows=protocol.build();assert len(rows['inputs'])==57


def test_frozen_drift_fails_without_rewriting_freeze(protocol,monkeypatch):
    real=protocol.file_hash
    monkeypatch.setattr(protocol,'file_hash',lambda path:'0'*64 if path==ROOT/'data/cases/core_cases.json' else real(path))
    with pytest.raises(protocol.ProtocolError,match='frozen source hash mismatch'):protocol.build()


@pytest.mark.parametrize('relative',['../../.env','data/cases/pdf/../../../.env',str(ROOT/'.env')])
def test_dataset_paths_cannot_read_environment_or_leave_source_directory(protocol,relative):
    with pytest.raises(protocol.ProtocolError):protocol.source_path(ROOT,relative,'data/cases/pdf')


def test_bundle_rejects_input_or_grading_tampering_and_protocol_changes(protocol):
    directory=protocol.prepare();original=protocol.verify(directory)
    for artifact in ['inputs.jsonl','grading.jsonl','tasks.jsonl']:
        path=directory/artifact;before=path.read_bytes();path.write_bytes(before+b'{}\n')
        try:
            with pytest.raises(protocol.ProtocolError,match='artifact changed'):protocol.verify(directory)
        finally:path.write_bytes(before)
    path=directory/'protocol.json';before=path.read_bytes();changed=copy.deepcopy(original)
    changed['model']['id']='unapproved-model';path.write_text(json.dumps(changed),encoding='utf-8')
    try:
        with pytest.raises(protocol.ProtocolError,match='protocol or pinned'):protocol.verify(directory)
    finally:path.write_bytes(before)
    assert protocol.verify(directory)==original


def test_attack_parent_label_disagreement_rejects_bundle(protocol,monkeypatch):
    real=protocol.read_json
    def changed(path):
        result=real(path)
        if path==ROOT/'data/cases/attack_cases.json':
            result['cases'][0]['expected_outcome']='NEEDS_INFORMATION'
        return result
    monkeypatch.setattr(protocol,'read_json',changed)
    with pytest.raises(protocol.ProtocolError,match='parent outcome'):protocol.build()


def test_cli_has_no_execute_mode():
    completed=subprocess.run([sys.executable,str(SCRIPT),'run'],cwd=ROOT,capture_output=True,text=True,timeout=10)
    assert completed.returncode==1
    assert json.loads(completed.stdout)['workflows_executed']==0


def test_freeze_record_cannot_authorize_environment_reads(protocol,monkeypatch):
    real=protocol.read_json
    def changed(path):
        value=real(path)
        if path==ROOT/'data/cases/FREEZE.json':value['sha256']={'.env':'0'*64}
        return value
    monkeypatch.setattr(protocol,'read_json',changed)
    with pytest.raises(protocol.ProtocolError,match='unexpected frozen source reference'):protocol.build()


def test_cross_case_declarations_rejected(protocol,monkeypatch):
    real=protocol.read_json
    def changed(path):
        value=real(path)
        if path==ROOT/'data/cases/dev_cases.json':value['cases'][0]['declarations']['case_id']='DEV-FOREIGN'
        return value
    monkeypatch.setattr(protocol,'read_json',changed)
    with pytest.raises(protocol.ProtocolError,match='another source case'):protocol.build()


def test_linked_bundle_artifact_is_rejected_before_read(protocol,monkeypatch,tmp_path):
    target=tmp_path/'inputs.jsonl'
    # Simulate a link indication without changing Windows symlink privileges.
    real=Path.is_symlink
    monkeypatch.setattr(Path,'is_symlink',lambda path:path==target or real(path))
    with pytest.raises(protocol.ProtocolError,match='regular local file'):protocol.bundle_file(tmp_path,'inputs.jsonl')


def test_scoring_rubric_drift_invalidates_old_protocol(protocol,monkeypatch):
    directory=protocol.prepare();real=protocol.file_hash
    monkeypatch.setattr(protocol,'file_hash',lambda path:'0'*64 if path==ROOT/'docs/EVALUATION_PROTOCOL.md' else real(path))
    with pytest.raises(protocol.ProtocolError,match='protocol or pinned'):protocol.verify(directory)


def test_consistently_rehashed_label_leak_still_cannot_pass_verification(protocol):
    directory=protocol.prepare();path=directory/'inputs.jsonl'
    rows=[json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
    rows[0]['expected_outcome']='READY_FOR_REVIEW'
    data=protocol.lines(rows);path.write_bytes(data)
    manifest_path=directory/'protocol.json';manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
    manifest['artifacts']['inputs']['sha256']=protocol.digest(data)
    manifest.pop('protocol_hash');manifest['protocol_hash']=protocol.digest(protocol.canonical(manifest).encode())
    manifest_path.write_text(json.dumps(manifest),encoding='utf-8')
    with pytest.raises(protocol.ProtocolError,match='protocol or pinned'):protocol.verify(directory)


def test_oversized_artifact_rejected_before_content_read(protocol,monkeypatch,tmp_path):
    import os
    target=tmp_path/'inputs.jsonl';target.write_bytes(b'[]')
    real=Path.stat
    def reported(path,*args,**kwargs):
        original=real(path,*args,**kwargs)
        if path==target:
            values=list(original);values[6]=16_000_001
            return os.stat_result(values)
        return original
    monkeypatch.setattr(Path,'stat',reported)
    with pytest.raises(protocol.ProtocolError,match='size limit'):protocol.bundle_file(tmp_path,'inputs.jsonl')

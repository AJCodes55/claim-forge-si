"""Offline development only: holdouts/PDF approvals never slip through the runner."""
import importlib.util
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest

ROOT=Path(__file__).resolve().parents[1]
DIRECTORY=ROOT/'eval/comparison'

@pytest.fixture
def runner(monkeypatch):
    monkeypatch.syspath_prepend(str(DIRECTORY))
    spec=importlib.util.spec_from_file_location('comparison_runner_fixture',DIRECTORY/'runner.py')
    module=importlib.util.module_from_spec(spec);monkeypatch.setitem(sys.modules,spec.name,module);spec.loader.exec_module(module)
    return module


def test_development_dry_run_isolates_all_three_modes_and_retains_pdf_blockers(runner):
    bundle=runner.protocol.prepare();directory,report=runner.dry_run(bundle)
    assert report['status']=='OFFLINE_DEVELOPMENT_CHECKED'
    assert (report['planned'],report['saved_review'],report['blocked'],report['failed'])==(36,30,6,0)
    assert report['offline'] and report['quality_metrics'] is False and report['model']=='fake-model'
    assert len(report['source_groups'])==10
    events=[json.loads(line) for line in (directory/'tasks.jsonl').read_text(encoding='utf-8').splitlines()]
    finals=[row for row in events if row['status']!='STARTED']
    assert len(finals)==36 and len({row['task_id'] for row in finals})==36
    assert all(row['source_case_id'].startswith('DEV-') for row in finals)
    for source in report['source_groups']:
        packets=[]
        for path in (directory/source['source_case_id']).glob('eval-*/run.sqlite3'):
            with sqlite3.connect(path) as conn:
                row=conn.execute('SELECT packet_hash,packet_json FROM evidence_runs').fetchone();packets.append(row)
                assert conn.execute('SELECT COUNT(*) FROM evidence_runs').fetchone()[0]==1
        assert len(packets)==3 and len(set(packets))==1
        assert packets[0][0]==source['packet_hash']
        with sqlite3.connect(directory/source['source_case_id']/'intake.sqlite3') as conn:
            assert json.loads(conn.execute('SELECT state_json FROM cases').fetchone()[0])['execution_state']=='VALIDATED'
            assert conn.execute('SELECT COUNT(*) FROM evidence_runs').fetchone()[0]==0


@pytest.mark.parametrize('case_id',['CORE-01','ATK-01'])
def test_holdout_selection_rejects_before_client_creation(runner,monkeypatch,case_id):
    bundle=runner.protocol.prepare()
    monkeypatch.setattr(runner,'fake_client',lambda:pytest.fail('holdout model dispatch'))
    with pytest.raises(runner.protocol.ProtocolError,match='only development'):
        runner.dry_run(bundle,case_id=case_id)


def test_pdf_development_case_stays_blocked_without_loading_reference_answer(runner,monkeypatch):
    bundle=runner.protocol.prepare()
    monkeypatch.setattr(runner,'fake_client',lambda:pytest.fail('unconfirmed PDF dispatch'))
    directory,report=runner.dry_run(bundle,case_id='DEV-002')
    assert (report['planned'],report['saved_review'],report['blocked'],report['failed'])==(3,0,3,0)
    assert report['source_groups']==[] and not list(directory.rglob('*.sqlite3'))


def test_input_replacement_after_verification_rejects_before_any_run(runner,monkeypatch):
    bundle=runner.protocol.prepare();real=runner.protocol.verify
    def replaced(path):
        metadata=real(path)
        artifact=Path(path)/'inputs.jsonl';artifact.write_bytes(artifact.read_bytes()+b'{}\n')
        return metadata
    monkeypatch.setattr(runner.protocol,'verify',replaced)
    monkeypatch.setattr(runner,'fake_client',lambda:pytest.fail('changed input dispatch'))
    with pytest.raises(runner.protocol.ProtocolError,match='changed before execution'):
        runner.dry_run(bundle)


def test_live_flag_is_not_a_supported_runner_command():
    value=subprocess.run([sys.executable,str(DIRECTORY/'runner.py'),'dry-run','not-a-bundle','--live'],cwd=ROOT,capture_output=True,text=True,timeout=10)
    assert value.returncode==2 and 'unrecognized arguments' in value.stderr


@pytest.mark.parametrize('stage',['preparation','mode','integrity'])
def test_faults_remain_in_report_without_dropping_or_replaying_tasks(runner,monkeypatch,stage):
    bundle=runner.protocol.prepare()
    if stage=='preparation':
        def broken(*args,**kwargs):raise RuntimeError('synthetic private failure')
        monkeypatch.setattr(runner,'prepare_investigation',broken)
    elif stage=='mode':
        real=runner.investigate_case
        calls=[]
        def broken(*args,**kwargs):
            calls.append(kwargs['workflow_mode'])
            if len(calls)==1:raise RuntimeError('synthetic private failure')
            return real(*args,**kwargs)
        monkeypatch.setattr(runner,'investigate_case',broken)
    else:
        # Simulate a failed post-run source integrity check after all three mode
        # results saved; it must invalidate the session despite zero task failures.
        real=runner.load_case
        def altered(*args,**kwargs):
            return real(*args,**kwargs).model_copy(update={'execution_state':'REVIEW'})
        monkeypatch.setattr(runner,'load_case',altered)
    directory,report=runner.dry_run(bundle,case_id='DEV-001')
    assert report['status']=='FAILED' and report['planned']==3
    assert report['saved_review']+report['failed']+report['blocked']==3
    expected={'preparation':(0,3),'mode':(2,1),'integrity':(3,0)}[stage]
    assert (report['saved_review'],report['failed'])==expected
    if stage=='mode':assert len(calls)==3 and len(set(calls))==3
    if stage=='integrity':assert any('integrity_failure' in group for group in report['source_groups'])
    events=(directory/'tasks.jsonl').read_text(encoding='utf-8')
    assert 'synthetic private failure' not in events
    finals=[json.loads(line) for line in events.splitlines() if json.loads(line)['status']!='STARTED']
    assert len(finals)==3 and len({row['task_id'] for row in finals})==3
    assert json.loads((directory/'report.json').read_text())==report

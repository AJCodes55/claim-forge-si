"""Shared initial packets must be identical while all mode state stays isolated."""
from contextlib import closing
from dataclasses import replace
from datetime import date
import json
from pathlib import Path

import pytest

from adjudicator.contracts.schemas import ClaimInput, PolicyDeclarations
from adjudicator.ingestion.errors import Conflict
from adjudicator.ingestion.intake import submit_claim,load_case,load_declarations
from adjudicator.llm.client import FakeModelClient,ModelReply
from adjudicator.storage.checks import get_check,record_check
from adjudicator.storage.db import connect
from adjudicator.storage.ledger import load_packet,load_result
from adjudicator.workflows.baseline import rule_m2
from adjudicator.workflows.investigation import investigate_case
from adjudicator.workflows.preparation import prepare_investigation,validate_preparation
from test_api import index

FIX=Path(__file__).parent/'fixtures/contracts/ClaimInput__structured_ready.json'
MODES=['ONE_PASS_BASELINE','FIXED_SEQUENCE_CONTROL','DYNAMIC_ADAPTIVE_WORKFLOW']

def client():
    return FakeModelClient([ModelReply(ok=True,model_id='fake-model',content='{"proposed_outcome":"NEEDS_INFORMATION","findings":[],"unresolved_issues":["Synthetic test only."]}',usage={'total_tokens':1}) for _ in range(12)])

def source(tmp_path,*,partial=False):
    conn=connect(tmp_path/'source.sqlite3');claim=ClaimInput.model_validate_json(FIX.read_text())
    declarations=PolicyDeclarations(case_id=claim.case_id,policy_period_start=None if partial else date(2024,1,1),
        policy_period_end=None if partial else date(2025,1,1),coverage_a_limit='350000.00',deductible_all_perils='2500.00')
    case=submit_claim(conn,tmp_path/'uploads',claim,declarations)
    return conn,case


def test_shared_packet_reused_without_repreparation_and_state_never_crosses_modes(tmp_path,index,monkeypatch):
    from adjudicator.workflows import investigation
    conn,case=source(tmp_path)
    try:
        prepared=prepare_investigation(conn,case_id=case.case_id,expected_case_version=case.version,index=index)
        original=prepared.packet_json
        monkeypatch.setattr(investigation,'_packet',lambda *a,**k:pytest.fail('shared preparation repeated'))
        results=[];packets=[]
        for n,mode in enumerate(MODES):
            with closing(connect(tmp_path/f'mode-{n}.sqlite3')) as isolated:
                conn.backup(isolated)
                result=investigate_case(isolated,case_id=case.case_id,run_id=f'run-mode-{n}',expected_case_version=case.version,
                    client_factory=client,index=index,workflow_mode=mode,shared_preparation=prepared)
                results.append(result);packets.append(load_packet(isolated,case_id=case.case_id,run_id=result.run_id).model_dump_json())
                assert result.counters.active_ms>=prepared.active_ms
                assert result.counters.tool_attempts>=2
                assert isolated.execute('SELECT COUNT(*) FROM evidence_runs').fetchone()[0]==1
                assert load_case(isolated,case.case_id).run_id==result.run_id
        assert packets==[original]*3
        assert len({r.run_id for r in results})==3 and len({r.packet_hash for r in results})==1
        assert results[0].counters.tool_attempts==2 and results[0].counters.model_calls==1
        assert load_case(conn,case.case_id).execution_state=='VALIDATED'
        assert conn.execute('SELECT COUNT(*) FROM evidence_runs').fetchone()[0]==0
    finally:conn.close()


@pytest.mark.parametrize('field,value',[('packet_json','{}'),('input_hash','0'*64),('active_ms',0),('policy_hash','0'*64)])
def test_tampered_preparation_rejected_before_model_or_state_change(tmp_path,index,field,value):
    conn,case=source(tmp_path)
    try:
        prepared=prepare_investigation(conn,case_id=case.case_id,expected_case_version=case.version,index=index)
        forged=replace(prepared,**{field:value})
        with pytest.raises(Conflict,match='receipt'):
            investigate_case(conn,case_id=case.case_id,run_id='run-forged',expected_case_version=case.version,
                client_factory=lambda:pytest.fail('client created for invalid preparation'),index=index,shared_preparation=forged)
        assert load_case(conn,case.case_id).execution_state=='VALIDATED'
        assert conn.execute('SELECT COUNT(*) FROM execution_calls').fetchone()[0]==0
    finally:conn.close()


@pytest.mark.parametrize('target',['claim','invoice','declarations','policy'])
def test_changed_authoritative_source_or_policy_rejects_prepared_snapshot(tmp_path,index,target):
    conn,case=source(tmp_path)
    try:
        prepared=prepare_investigation(conn,case_id=case.case_id,expected_case_version=case.version,index=index)
        if target=='claim':
            row=json.loads(conn.execute('SELECT claim_json FROM cases').fetchone()[0]);row['location']['latitude']=30.1234
            conn.execute('UPDATE cases SET claim_json=?',(json.dumps(row),))
        elif target=='invoice':
            row=json.loads(conn.execute('SELECT invoice_json FROM confirmed_invoices').fetchone()[0]);row['stated_total']='1.00'
            conn.execute('UPDATE confirmed_invoices SET invoice_json=?',(json.dumps(row),))
        elif target=='declarations':
            row=json.loads(conn.execute('SELECT declarations_json FROM declarations').fetchone()[0]);row['deductible_all_perils']='0.00'
            conn.execute('UPDATE declarations SET declarations_json=?',(json.dumps(row),))
        else:
            index.provenance['test_changed']='true'
        with pytest.raises(Conflict,match='source or policy'):
            validate_preparation(prepared,conn,case_id=case.case_id,index=index)
    finally:
        index.provenance.pop('test_changed',None);conn.close()


def test_partial_dates_preserve_deductible_without_period_satisfaction_or_false_m2(tmp_path,index):
    conn,case=source(tmp_path,partial=True)
    try:
        prepared=prepare_investigation(conn,case_id=case.case_id,expected_case_version=case.version,index=index)
        result=investigate_case(conn,case_id=case.case_id,run_id='run-partial',expected_case_version=case.version,
            client_factory=client,index=index,shared_preparation=prepared)
        packet=load_packet(conn,case_id=case.case_id,run_id=result.run_id)
        assert rule_m2(packet) is None
        assert result.triage_outcome=='NEEDS_INFORMATION'
        assert get_check(conn,case_id=case.case_id,run_id=result.run_id,name='POLICY_PERIOD').check.status=='UNRESOLVED'
        assert get_check(conn,case_id=case.case_id,run_id=result.run_id,name='POLICY_DEDUCTIBLE').check.status=='SATISFIED'
        assert load_declarations(conn,case.case_id).deductible_all_perils==2500
    finally:conn.close()


def test_shared_preparation_time_is_charged_before_any_dispatch(tmp_path,index):
    from adjudicator.workflows.budget import BudgetExceeded
    conn,case=source(tmp_path)
    try:
        prepared=prepare_investigation(conn,case_id=case.case_id,expected_case_version=case.version,index=index)
        assert prepared.active_ms>0
        with pytest.raises(BudgetExceeded):
            investigate_case(conn,case_id=case.case_id,run_id='run-no-time',expected_case_version=case.version,index=index,
                shared_preparation=prepared,max_active_seconds=.000001,client_factory=lambda:pytest.fail('exhausted preparation dispatched'))
        assert load_case(conn,case.case_id).execution_state=='VALIDATED'
        assert conn.execute('SELECT COUNT(*) FROM execution_calls').fetchone()[0]==0
    finally:conn.close()


def test_period_check_cannot_be_forged_satisfied_with_missing_dates(tmp_path,index):
    from adjudicator.contracts.schemas import EvidencePacket
    from adjudicator.storage.ledger import create_run,LedgerError
    from adjudicator.storage.checks import initialize_checks
    conn,case=source(tmp_path,partial=True)
    try:
        prepared=prepare_investigation(conn,case_id=case.case_id,expected_case_version=case.version,index=index)
        packet=EvidencePacket.model_validate_json(prepared.packet_json)
        create_run(conn,packet,case_id=case.case_id,run_id='run-partial-registry')
        initialize_checks(conn,case_id=case.case_id,run_id='run-partial-registry')
        current=get_check(conn,case_id=case.case_id,run_id='run-partial-registry',name='POLICY_PERIOD')
        forged=type(current.check)(**{**current.check.model_dump(),'status':'SATISFIED','evidence_ids':[*current.check.evidence_ids,'ev_decl']})
        with pytest.raises(LedgerError,match='submitted declarations'):
            record_check(conn,forged,case_id=case.case_id,run_id='run-partial-registry',questions=current.questions,attempt_id='att_forged_period',expected_revision=current.revision)
    finally:conn.close()


def test_receipt_is_process_bound_even_if_key_and_memory_are_inherited(tmp_path,index,monkeypatch):
    from adjudicator.workflows import preparation
    conn,case=source(tmp_path)
    try:
        prepared=prepare_investigation(conn,case_id=case.case_id,expected_case_version=case.version,index=index)
        original_pid=preparation.os.getpid()
        monkeypatch.setattr(preparation.os,'getpid',lambda:original_pid+1)
        with pytest.raises(Conflict,match='another process'):
            validate_preparation(prepared,conn,case_id=case.case_id,index=index)
        assert load_case(conn,case.case_id).execution_state=='VALIDATED'
    finally:conn.close()


def test_source_drift_between_initial_validation_and_transition_cannot_dispatch(tmp_path,index,monkeypatch):
    from adjudicator.workflows import investigation
    conn,case=source(tmp_path)
    try:
        prepared=prepare_investigation(conn,case_id=case.case_id,expected_case_version=case.version,index=index)
        real=investigation.validate_preparation
        calls=[]
        def race(*args,**kwargs):
            calls.append(True)
            if len(calls)==2:
                row=json.loads(conn.execute('SELECT declarations_json FROM declarations').fetchone()[0])
                row['deductible_all_perils']='0.00'
                conn.execute('UPDATE declarations SET declarations_json=?',(json.dumps(row),))
            return real(*args,**kwargs)
        monkeypatch.setattr(investigation,'validate_preparation',race)
        with pytest.raises(Conflict,match='source or policy'):
            investigate_case(conn,case_id=case.case_id,run_id='run-transition-drift',expected_case_version=case.version,
                index=index,shared_preparation=prepared,client_factory=lambda:pytest.fail('drift dispatched model'))
        assert len(calls)==2
        assert load_case(conn,case.case_id).execution_state=='VALIDATED'
        assert conn.execute('SELECT COUNT(*) FROM evidence_runs').fetchone()[0]==0
        assert conn.execute('SELECT COUNT(*) FROM execution_calls').fetchone()[0]==0
        assert load_declarations(conn,case.case_id).deductible_all_perils==2500
    finally:conn.close()

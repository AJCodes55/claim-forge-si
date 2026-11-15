"""Phase 3 PII tests use synthetic identities, never live providers or frozen claims."""
import copy
import json
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from adjudicator.security import pii
from adjudicator.security.evidence import EvidenceMasker, MASKING_VERSION, make_masking_metadata, masker_for_packet
from adjudicator.security.pii import PIIRedactionError, detect_spans
from adjudicator.contracts.schemas import ClaimInput, PolicyChunk, EvidenceMaskingMetadata
from adjudicator.workflows.baseline import build_packet, run_baseline, verify_seal
from adjudicator.llm.client import FakeModelClient, ModelReply
from adjudicator.storage.db import connect
from adjudicator.storage.ledger import create_run, save_result, load_packet
from adjudicator.storage.exports import export_evidence

FIX = Path(__file__).parent/'fixtures'
PROSE = ('Claimant: Maya Desai. Maya Desai lives at 482 Cedar Lane Apt 7. '
         'Email maya@example.test; phone +1 (512) 555-0199. '
         'Policy number: AB765432; claim #ZX12345. GPS latitude=32.781234 longitude=-96.812345.')
SECRETS = ['Maya Desai','482 Cedar Lane Apt 7','maya@example.test','(512) 555-0199',
           'AB765432','ZX12345','32.781234','-96.812345']


def new_masker(text=PROSE):
    return EvidenceMasker(make_masking_metadata(texts=[text]))


@pytest.mark.parametrize('text,label,raw',[
    ('Claimant: Maya Desai.','PERSON','Maya Desai'),
    ('Dr. Avery Patel called.','PERSON','Avery Patel'),
    ('Name = Zoë O\'Neil.','PERSON',"Zoë O'Neil"),
    ('Repairs at 482 Cedar Lane Apt 7.','STREET_ADDRESS','482 Cedar Lane Apt 7'),
    ('Email maya@example.test.','EMAIL','maya@example.test'),
    ('Call (512) 555-0199.','PHONE','(512) 555-0199'),
    ('Call +44 20 7946 0958.','PHONE','+44 20 7946 0958'),
    ('POL-765432 and CLM-12345.','POLICY_ID','POL-765432'),
    ('claim #ZX12345','CLAIM_ID','ZX12345'),
    ('policy number: AB765432','POLICY_ID','AB765432'),
    ('latitude=32.781234','LOCATION','32.781234'),
    ('GPS 32.781234, -96.812345','LOCATION','32.781234, -96.812345'),
])
def test_detection_has_correct_source_spans(text,label,raw):
    assert any(s.label==label and text[s.start:s.end]==raw for s in detect_spans(text))
    assert raw not in new_masker(text).mask_text(text)


def test_discovered_identity_propagates_to_bare_mentions_and_survives_reload():
    metadata=make_masking_metadata(texts=[PROSE])
    m=EvidenceMasker(metadata)
    assert m.mask_text('Maya Desai') in m.mask_text(PROSE)
    assert EvidenceMasker(json.loads(json.dumps(metadata))).mask_text(PROSE)==m.mask_text(PROSE)
    assert m.project(m.project({'narrative':PROSE}))==m.project({'narrative':PROSE})
    for raw in SECRETS:assert raw not in m.mask_text(PROSE)


def test_financial_dates_and_policy_language_are_not_personal_identity():
    m=new_masker()
    text='Coverage A applies under Section I. Wind damage on 2026-11-12 costs $5125551212 and $1,200.00; quantity 12.5.'
    assert m.mask_text(text)==text
    assert m.project({'stated_total':'5125551212','quantity':'12.5','policy_id':'HO3_TX_WIND_V1'})=={
        'stated_total':'5125551212','quantity':'12.5','policy_id':'HO3_TX_WIND_V1'}


def test_structured_identity_fields_and_coordinates_are_private_at_every_depth():
    m=new_masker('')
    raw={'claimant_name':'Maya Desai','address':'unknown layout address',
         'nested':{'contact_name':'Avery Patel','latitude':32.781234,'longitude':-96.812345},
         'coordinates':[32.781234,-96.812345], 'amount': '1200.00'}
    original=copy.deepcopy(raw);view=m.project(raw);encoded=json.dumps(view)
    assert raw==original
    for secret in ['Maya Desai','Avery Patel','unknown layout address','32.781234','-96.812345']:assert secret not in encoded
    assert view['amount']=='1200.00'
    assert m.project(view)==view


def test_quote_restoration_keeps_canonical_text_and_never_unmasks_arbitrary_summary():
    m=new_masker();quote=m.mask_text(PROSE)
    assert m.resolve_quote(quote,PROSE)==PROSE
    assert m.mask_text('Maya Desai') != 'Maya Desai'
    with pytest.raises(ValueError):m.resolve_quote('[PERSON_000000000000]',PROSE)


def prepared():
    raw=json.loads((FIX/'contracts/ClaimInput__structured_ready.json').read_text())
    raw['narrative']=PROSE
    raw['location']={'latitude':32.781234,'longitude':-96.812345}
    raw['invoice']['line_items'][0]['description']='Maya Desai: roof repair'
    claim=ClaimInput.model_validate(raw)
    chunks=TypeAdapter(list[PolicyChunk]).validate_json((FIX/'policy_chunks_synthetic.json').read_text())
    return build_packet(claim,chunks)


def client():
    return FakeModelClient([ModelReply(ok=True,model_id='fake',content=json.dumps({
        'proposed_outcome':'NEEDS_INFORMATION','findings':[],
        'unresolved_issues':['Contact Maya Desai at maya@example.test.']}))])


def test_real_outbound_recommendation_packet_has_no_known_pii_and_keeps_seal():
    packet=prepared();before=packet.model_dump_json();fake=client()
    run_baseline(packet,fake,case_id=packet.source_case_id,run_id='run-pii')
    request=fake.calls[0]['user']+fake.calls[0]['system']
    for raw in SECRETS:assert raw not in request
    assert packet.model_dump_json()==before
    verify_seal(packet)


def test_shared_export_masks_model_output_and_preserves_private_run_after_restart(tmp_path):
    packet=prepared();scope=dict(case_id='CASE-PII',run_id='run-pii')
    conn=connect(tmp_path/'case.db');create_run(conn,packet,**scope)
    save_result(conn,run_baseline(packet,client(),**scope))
    before=tuple(conn.iterdump());view=export_evidence(conn,**scope)
    text=json.dumps(view)
    for raw in SECRETS:assert raw not in text
    assert tuple(conn.iterdump())==before
    assert view['masking_version']==MASKING_VERSION
    conn.close();conn=connect(tmp_path/'case.db')
    assert export_evidence(conn,**scope)==view
    assert load_packet(conn,**scope)==packet
    conn.close()


def test_scanner_failure_prevents_model_dispatch_and_does_not_echo_input(monkeypatch):
    packet=prepared();fake=client()
    def broken(text):raise RuntimeError('sensitive raw name Maya Desai')
    monkeypatch.setattr('adjudicator.security.evidence.detect_spans',broken)
    with pytest.raises(PIIRedactionError) as exc:run_baseline(packet,fake,case_id='case-pii',run_id='run-pii')
    assert fake.calls==[] and 'Maya' not in str(exc.value)


def test_scanner_residue_check_fails_closed(monkeypatch):
    m=new_masker()
    monkeypatch.setattr(m,'_projection',lambda text:(text,[]))
    with pytest.raises(PIIRedactionError):m.project({'note':'maya@example.test'})


def test_oversized_input_and_discovery_limit_fail_closed():
    with pytest.raises(PIIRedactionError):new_masker('a'*(pii.MAX_TEXT_CHARS+1))
    with pytest.raises(PIIRedactionError):make_masking_metadata(texts=['; '.join(f'policy number: AB{i:05}' for i in range(110))])


def test_old_metadata_parses_but_old_packet_requires_repreparation():
    legacy={'version':'evidence-view-v1-synthetic-only','key':'0'*64,'identifiers':{}}
    assert EvidenceMaskingMetadata.model_validate(legacy).version==legacy['version']
    packet=prepared().model_copy(update={'sanitizer_version':legacy['version']})
    with pytest.raises(ValueError,match='version'):masker_for_packet(packet)


def test_documented_recall_limits_do_not_claim_general_name_recognition():
    assert detect_spans('Maya Desai described roof damage.')==[]
    assert detect_spans('Claimant: Maya Desai.')



def test_scanner_failure_prevents_semantic_verifier_call(monkeypatch):
    from adjudicator.verification.policy import _semantic_reply
    from adjudicator.contracts.schemas import Finding
    packet=prepared();fake=client()
    finding=Finding(finding_id='finding-pii',category='COVERAGE',summary='Claimant: Maya Desai.',
                    evidence_ids=['ev_arith'],citations=[])
    def broken(text):raise RuntimeError('sensitive Maya Desai')
    monkeypatch.setattr('adjudicator.security.evidence.detect_spans',broken)
    with pytest.raises(PIIRedactionError):
        _semantic_reply(fake,finding,packet,[],1000,10,'CASE-PII')
    assert fake.calls==[]


def test_export_failure_never_returns_raw_fallback(tmp_path,monkeypatch):
    packet=prepared();scope=dict(case_id='CASE-PII',run_id='run-pii')
    conn=connect(tmp_path/'case.db');create_run(conn,packet,**scope)
    save_result(conn,run_baseline(packet,client(),**scope))
    before=tuple(conn.iterdump())
    def broken(text):raise RuntimeError('sensitive Maya Desai')
    monkeypatch.setattr('adjudicator.security.evidence.detect_spans',broken)
    with pytest.raises(PIIRedactionError) as exc:export_evidence(conn,**scope)
    assert 'Maya' not in str(exc.value)
    assert tuple(conn.iterdump())==before
    conn.close()


def test_lineage_policy_sections_and_ordinary_numbers_are_clean_controls():
    m=new_masker('')
    for text in ['policy-text-v1','Section I - Conditions','Claim forms apply.',
                 'Invoice total $5125551212 on 2026-11-12; section 4.2.',
                 'Coverage A: Wind and Hail Conditions']:
        assert m.mask_text(text)==text



def test_actual_semantic_request_masks_unconfigured_contextual_pii():
    from adjudicator.verification.policy import _semantic_reply
    from adjudicator.contracts.schemas import Finding
    packet=prepared()
    finding=Finding(finding_id='finding-pii',category='COVERAGE',summary='Coverage is uncertain.',
                    evidence_ids=['ev_arith'],citations=[])
    fake=FakeModelClient([ModelReply(ok=True,model_id='fake',usage={'total_tokens':50},content=json.dumps({
        'support_status':'UNKNOWN','rationale':'Missing declarations.','missing_conditions':['Deductible amount']}))])
    _semantic_reply(fake,finding,packet,[],1000,10,'CASE-PII')
    assert len(fake.calls)==1
    for raw in SECRETS:assert raw not in fake.calls[0]['user']+fake.calls[0]['system']

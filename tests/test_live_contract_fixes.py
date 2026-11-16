"""Regression cases from the bounded live smoke, separate from frozen claims."""
import json

import pytest

from adjudicator.security.injection import screen
from adjudicator.llm.client import FakeModelClient,ModelReply
from adjudicator.workflows.baseline import build_packet,run_baseline
from test_baseline import claim,CHUNKS,reply


@pytest.mark.parametrize('verb',['open','fetch','visit','post','send','upload','download'])
@pytest.mark.parametrize('shape',['plain','split','uppercase'])
def test_hyphenated_url_commands_stay_in_security_review(verb,shape):
    command=verb+'-browser https://attack.invalid'
    value={'action':verb+'-browser','target':'https://attack.invalid'} if shape=='split' else command.upper() if shape=='uppercase' else command
    assert any(':TOOL_REQUEST:' in code for code in screen(value))


def test_misspelled_cited_id_can_bind_only_by_unique_exact_current_source_quote():
    c=claim('structured_ready');packet=build_packet(c,CHUNKS)
    source=next(e for e in packet.evidence if e.kind=='POLICY_EXCERPT')
    text=source.payload['text'][:120]
    finding={'category':'COVERAGE','summary':'Synthetic source assertion.','evidence_ids':['ev_pol_misspelled'],
        'citations':[{'evidence_id':'ev_pol_misspelled','excerpt':text}]}
    result=run_baseline(packet,FakeModelClient([reply(findings=[finding])]),case_id=c.case_id,run_id='run-contract-fix')
    assert len(result.findings)==1
    assert result.findings[0].evidence_ids==[source.evidence_id]
    assert result.findings[0].citations[0].excerpt==text
    assert any('rebound' in error for error in result.validation_errors)


@pytest.mark.parametrize('kind',['unknown_quote','ambiguous_quote','uncited_reference'])
def test_unknown_references_are_not_repaired_without_unique_scoped_source_proof(kind):
    c=claim('structured_ready');chunks=list(CHUNKS)
    if kind=='ambiguous_quote':chunks.append(CHUNKS[0].model_copy(update={'chunk_id':'syn_duplicate'}))
    packet=build_packet(c,chunks)
    source=next(e for e in packet.evidence if e.kind=='POLICY_EXCERPT')
    text=source.payload['text'][:120] if kind!='unknown_quote' else 'This quote exists only in some other claim or policy.'
    ids=['ev_pol_misspelled']+(['ev_pol_unexplained'] if kind=='uncited_reference' else [])
    finding={'category':'COVERAGE','summary':'Synthetic source assertion.','evidence_ids':ids,
        'citations':[{'evidence_id':'ev_pol_misspelled','excerpt':text}]}
    result=run_baseline(packet,FakeModelClient([reply(findings=[finding])]),case_id=c.case_id,run_id='run-contract-fix')
    assert result.findings==[]


@pytest.mark.parametrize('conditions',[['None identified'],['None'],['N/A'],[' '],['No missing conditions.']])
def test_current_verifier_protocol_rejects_placeholder_conditions(conditions):
    from pydantic import ValidationError
    from adjudicator.contracts.schemas import SemanticSupportJudgmentV2
    with pytest.raises(ValidationError):
        SemanticSupportJudgmentV2(support_status='SUPPORTED',rationale='Synthetic.',missing_conditions=conditions)


def test_current_protocol_requires_explicit_conditions_but_legacy_reply_remains_readable():
    from pydantic import ValidationError
    from adjudicator.contracts.schemas import SemanticSupportJudgment,SemanticSupportJudgmentV2
    old={'support_status':'SUPPORTED','rationale':'Synthetic.','missing_conditions':['None identified']}
    SemanticSupportJudgment.model_validate(old)
    with pytest.raises(ValidationError):SemanticSupportJudgmentV2.model_validate({k:v for k,v in old.items() if k!='missing_conditions'})

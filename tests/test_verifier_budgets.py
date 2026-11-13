"""Semantic assessment shares the recommendation's global allowance."""
import json
from contextlib import closing
from pathlib import Path

import pytest

from adjudicator.contracts.schemas import BudgetCounters, ClaimInput, Finding, InvestigationResult, PolicyCitation
from adjudicator.llm.client import FakeModelClient, ModelReply
from adjudicator.retrieval.policy import load_policy
from adjudicator.storage.db import connect
from adjudicator.storage.ledger import create_run
from adjudicator.verification.policy import assess_policy_finding
from adjudicator.verification.service import validate_policy_result
from adjudicator.workflows.baseline import build_packet
from adjudicator.workflows.budget import RunBudget

ROOT = Path(__file__).parents[1]
SCOPE = dict(case_id='case-budget-support', run_id='run-budget-support')
JUDGMENT = json.dumps({'support_status':'SUPPORTED','rationale':'Synthetic narrow deductible assertion is supported.','missing_conditions':[]})


@pytest.fixture
def source():
    index = load_policy(ROOT/'configs/policy_manifest.json')
    claim = ClaimInput.model_validate_json((ROOT/'tests/fixtures/contracts/ClaimInput__structured_ready.json').read_text())
    packet = build_packet(claim,index.initial_chunks(claim.policy_id,claim.policy_version),policy_provenance=index.provenance)
    entries = [e.model_copy(update=SCOPE) for e in packet.evidence]
    entry = next(e for e in entries if e.payload.get('section')=='DEDUCTIBLE')
    finding = Finding(finding_id='f0',category='COVERAGE',  # D-042: checker scope
        summary='A deductible shown in the declarations applies.',
        evidence_ids=[entry.evidence_id],citations=[PolicyCitation(evidence_id=entry.evidence_id,policy_id=packet.policy_id,
        policy_version=packet.policy_version,page_number=entry.payload['page_number'],section=entry.payload['section'],
        chunk_id=entry.payload['chunk_id'],excerpt=entry.payload['text'][:120])])
    return index,packet,entries,finding


def assess(source,budget,client):
    index,packet,entries,finding=source
    return assess_policy_finding(finding,packet=packet,entries=entries,index=index,client=client,budget=budget,
        remaining_tokens=2000,deadline_s=10,**SCOPE)


def test_recommendation_consumption_denies_verifier_before_dispatch(source):
    budget=RunBudget(max_tokens=100,counters=BudgetCounters(model_calls=1,tokens_used=100,tokens_reserved=100))
    client=FakeModelClient([])
    audit=assess(source,budget,client)
    assert audit.support_status=='UNKNOWN' and not client.calls
    assert audit.counters.model_calls==0 and audit.counters.tokens_reserved==0 and audit.counters.tokens_used==0
    assert budget.snapshot().model_calls==1 and budget.reason=='BUDGET_TOKENS_EXHAUSTED'
    assert 'budget' in audit.rationale.lower()


def test_unknown_prior_usage_cannot_fund_semantic_support(source):
    budget=RunBudget(counters=BudgetCounters(model_calls=1,tokens_used=None,tokens_reserved=4000))
    client=FakeModelClient([])
    audit=assess(source,budget,client)
    assert audit.support_status=='UNKNOWN' and audit.counters.model_calls==0 and not client.calls
    assert budget.snapshot().tokens_used is None


def test_two_findings_share_allowance_and_global_counters_are_not_added_twice(source):
    index,packet,entries,finding=source
    budget=RunBudget(max_tokens=100,counters=BudgetCounters(tool_attempts=2,model_calls=1,tokens_used=20,tokens_reserved=50))
    initial=budget.snapshot()
    result=InvestigationResult(**SCOPE,case_version=1,workflow_mode='ONE_PASS_BASELINE',packet_hash=packet.packet_hash,
        triage_outcome='NEEDS_INFORMATION',findings=[finding,finding.model_copy(update={'finding_id':'f1'})],
        unresolved_issues=['finding f0: policy support requires verification','finding f1: policy support requires verification'],
        arithmetic=packet.arithmetic,stop_reason='CHECKS_COMPLETED',counters=initial,prompt_version='synthetic')
    client=FakeModelClient([ModelReply(ok=True,model_id='fake',content=JUDGMENT,usage={'total_tokens':80})])
    with closing(connect(':memory:')) as conn:
        create_run(conn,packet,**SCOPE)
        validated,audits=validate_policy_result(conn,result,index,client=client,budget=budget,remaining_tokens=2000,deadline_s=10)
    assert [a.support_status for a in audits]==['SUPPORTED','UNKNOWN']
    assert len(client.calls)==1 and validated.counters.model_calls==2 and validated.counters.tokens_used==100
    assert validated.counters.tokens_reserved==130 and validated.stop_reason=='BUDGET_TOKENS_EXHAUSTED'
    assert validated.triage_outcome=='NEEDS_INFORMATION'


def test_late_semantic_response_stays_unknown_and_records_real_call(source):
    now=[0.0]
    budget=RunBudget(max_active_seconds=1,clock=lambda:now[0])
    class Late(FakeModelClient):
        def complete(self,*args,**kwargs):
            now[0]=2.0
            return super().complete(*args,**kwargs)
    client=Late([ModelReply(ok=True,model_id='fake',content=JUDGMENT,usage={'total_tokens':50})])
    audit=assess(source,budget,client)
    assert len(client.calls)==1 and audit.counters.model_calls==1 and audit.counters.tokens_used==50
    assert audit.support_status=='UNKNOWN' and budget.reason=='BUDGET_TIME_EXHAUSTED'
    assert audit.counters.active_ms==2000

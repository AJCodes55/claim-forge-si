"""Trusted follow-up summaries are scoped immutable interpretations, not evidence."""
from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from adjudicator.contracts.schemas import ClaimInput, PolicyChunk, WorkflowDecision
from adjudicator.storage.db import connect
from adjudicator.storage.decisions import append_decision, list_decisions
from adjudicator.storage.ledger import LedgerConflict, LedgerError, LedgerNotFound, create_run
from adjudicator.workflows.baseline import build_packet

FIX = Path(__file__).parent / 'fixtures'
SCOPE = dict(case_id='case-decisions', run_id='run-decisions')


@pytest.fixture
def stored(tmp_path):
    path = tmp_path / 'decisions.sqlite3'
    conn = connect(path)
    claim = ClaimInput.model_validate_json((FIX / 'contracts/ClaimInput__structured_ready.json').read_text())
    chunks = TypeAdapter(list[PolicyChunk]).validate_json((FIX / 'policy_chunks_synthetic.json').read_text())
    create_run(conn, build_packet(claim, chunks), **SCOPE)
    yield conn, path
    conn.close()


def decision(**changes):
    data = dict(**SCOPE, decision_id='decision-001', action='REQUEST_CLARIFICATION',
                gap='Invoice discrepancy needs a human explanation.', check_name='ARITHMETIC',
                evidence_ids=['ev_arith'], selected_at='2026-11-12T18:00:00Z')
    return WorkflowDecision.model_validate({**data, **changes})


def test_append_replay_reload_and_insertion_order(stored):
    conn, path = stored
    first = decision()
    second = decision(decision_id='decision-002', action='NO_FOLLOWUP', check_name=None,
                      gap='No additional allowed follow-up is needed.')
    assert append_decision(conn, first) == first
    assert append_decision(conn, first) == first
    assert append_decision(conn, second) == second
    assert list_decisions(conn, **SCOPE) == [first, second]
    other = connect(path)
    try:
        assert list_decisions(other, **SCOPE) == [first, second]
    finally:
        other.close()
    with pytest.raises(LedgerConflict):
        append_decision(conn, first.model_copy(update={'gap':'Changed payload'}))
    assert list_decisions(conn, **SCOPE) == [first, second]


@pytest.mark.parametrize('changes', [dict(case_id='wrong-case'), dict(run_id='wrong-run'),
                                    dict(evidence_ids=['ev_nonexistent'])])
def test_append_requires_existing_run_and_same_scope_evidence(stored, changes):
    with pytest.raises(LedgerNotFound):
        append_decision(stored[0], decision(**changes))
    assert list_decisions(stored[0], **SCOPE) == []


def test_read_requires_existing_run_and_checks_stored_scope(stored):
    conn, _ = stored
    append_decision(conn, decision())
    with pytest.raises(LedgerNotFound):
        list_decisions(conn, case_id='wrong-case', run_id=SCOPE['run_id'])
    changed = decision(case_id='wrong-case')
    conn.execute('UPDATE workflow_decisions SET decision_json=? WHERE decision_id=?',
                 (changed.model_dump_json(), changed.decision_id))
    with pytest.raises(LedgerError, match='scope'):
        list_decisions(conn, **SCOPE)


@pytest.mark.parametrize('changes', [dict(action='RUN_SHELL'), dict(action='RETRIEVE_POLICY', check_name='WEATHER'),
    dict(action='RETRIEVE_POLICY', check_name=None), dict(action='REQUEST_CLARIFICATION', check_name=None),
    dict(action='NO_FOLLOWUP', check_name='ARITHMETIC'), dict(gap='   '), dict(gap='x'*501),
    dict(evidence_ids=['ev_arith','ev_arith']), dict(query='untrusted query')])
def test_decision_contract_rejects_invalid_action_or_summary(changes):
    with pytest.raises(ValidationError):
        decision(**changes)


def test_policy_retrieval_decision_accepts_only_trusted_check(stored):
    item = decision(action='RETRIEVE_POLICY', check_name='POLICY_EXCLUSIONS', gap='Exclusion passage missing.')
    assert append_decision(stored[0], item) == item

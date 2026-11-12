"""Required-check revisions survive restart and cannot be reset by stale callbacks."""
import json
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from adjudicator.contracts.schemas import ClaimInput, PolicyChunk, PolicyQuestionResult, RequiredCheck, ToolResult
from adjudicator.storage.checks import get_check, initialize_checks, list_check_history, list_checks, record_check
from adjudicator.storage.db import connect
from adjudicator.storage.ledger import LedgerConflict, LedgerError, LedgerNotFound, create_run, record_tool_result
from adjudicator.workflows.baseline import _hash, build_packet

FIX = Path(__file__).parent / 'fixtures'
SCOPE = dict(case_id='case-checks', run_id='run-checks')


@pytest.fixture
def packet():
    claim = ClaimInput.model_validate_json((FIX / 'contracts/ClaimInput__structured_ready.json').read_text())
    chunks = TypeAdapter(list[PolicyChunk]).validate_json((FIX / 'policy_chunks_synthetic.json').read_text())
    question = PolicyQuestionResult(check_name='POLICY_COVERAGE', query='dwelling coverage',
                                    chunk_ids=[chunks[0].chunk_id], excerpts=[chunks[0]])
    return build_packet(claim, chunks, policy_provenance={'selections': [question.model_dump(mode='json')]})


def setup(conn, packet):
    create_run(conn, packet, **SCOPE)
    return initialize_checks(conn, **SCOPE)


def weather(conn, status='TIMEOUT', attempt='att-weather-1', evidence_id=None):
    data = json.loads((FIX / 'contracts/ToolResult__weather_timeout.json').read_text())
    data.update(attempt_id=attempt, status=status, evidence_id=evidence_id)
    if status == 'OK':
        data.update(data={'gust': 30}, error=None)
    tool = ToolResult.model_validate(data)
    return record_tool_result(conn, tool, query_or_check='incident wind', **SCOPE)


def test_initialization_restart_and_policy_is_not_proof(tmp_path, packet):
    path = tmp_path / 'checks.sqlite3'
    conn = connect(path)
    records = setup(conn, packet)
    assert len(records) == 6
    assert get_check(conn, name='ARITHMETIC', **SCOPE).check.status == 'SATISFIED'
    assert get_check(conn, name='WEATHER', **SCOPE).check.status == 'PENDING'
    coverage = get_check(conn, name='POLICY_COVERAGE', **SCOPE)
    assert coverage.check.status == 'UNRESOLVED' and coverage.questions
    assert coverage.check.evidence_ids
    assert get_check(conn, name='POLICY_PERIOD', **SCOPE).check.status == 'UNRESOLVED'
    conn.close()
    conn = connect(path)
    assert list_checks(conn, **SCOPE) == records
    assert initialize_checks(conn, **SCOPE) == records


@pytest.mark.parametrize('fixture,status', [('structured_mismatch', 'SATISFIED'), ('structured_no_tax_rule', 'UNRESOLVED')])
def test_arithmetic_completion_is_separate_from_materiality(fixture, status, packet):
    conn = connect(':memory:')
    claim = ClaimInput.model_validate_json((FIX / f'contracts/ClaimInput__{fixture}.json').read_text())
    setup(conn, build_packet(claim, packet.policy_chunks))
    check = get_check(conn, name='ARITHMETIC', **SCOPE).check
    assert check.status == status
    if status == 'UNRESOLVED':
        assert 'tax' in check.note


def test_failed_weather_recovers_and_old_replay_cannot_poison_current(packet):
    conn = connect(':memory:')
    setup(conn, packet)
    failed = weather(conn)
    check = RequiredCheck(name='WEATHER', status='FAILED', evidence_ids=[failed.evidence_id], note='timeout')
    first = record_check(conn, check, attempt_id='att-weather-1', expected_revision=1, **SCOPE)
    usable = weather(conn, 'OK', 'att-weather-2', 'ev_wind_recovered')
    success = RequiredCheck(name='WEATHER', status='SATISFIED', evidence_ids=[usable.evidence_id])
    second = record_check(conn, success, attempt_id='att-weather-2', expected_revision=2, **SCOPE)
    assert second.check.superseded_attempt_ids == ['att-weather-1']
    assert record_check(conn, check, attempt_id='att-weather-1', expected_revision=1, **SCOPE) == first
    assert get_check(conn, name='WEATHER', **SCOPE) == second
    with pytest.raises(LedgerConflict):
        record_check(conn, check, attempt_id='att-weather-late', expected_revision=1, **SCOPE)
    with pytest.raises(LedgerConflict):
        record_check(conn, check.model_copy(update={'note': 'changed'}), attempt_id='att-weather-1', expected_revision=1, **SCOPE)
    assert len(list_check_history(conn, name='WEATHER', **SCOPE)) == 3
    assert get_check(conn, name='WEATHER', **SCOPE) == second
    initialize_checks(conn, **SCOPE)
    assert get_check(conn, name='WEATHER', **SCOPE) == second


def test_revision_compare_and_swap_across_connections(tmp_path, packet):
    path = tmp_path / 'checks.sqlite3'
    conn = connect(path)
    setup(conn, packet)
    other = connect(path)
    check = RequiredCheck(name='WEATHER', status='UNRESOLVED', note='awaiting context')
    record_check(conn, check, attempt_id='att-first', expected_revision=1, **SCOPE)
    with pytest.raises(LedgerConflict):
        record_check(other, check, attempt_id='att-second', expected_revision=1, **SCOPE)
    assert get_check(other, name='WEATHER', **SCOPE).attempt_id == 'att-first'


@pytest.mark.parametrize('name,evidence,status', [
    ('WEATHER', [], 'SATISFIED'), ('WEATHER', ['ev_arith'], 'SATISFIED'),
    ('WEATHER', ['ev_missing'], 'UNRESOLVED'),
    ('POLICY_COVERAGE', ['ev_arith'], 'UNRESOLVED'),
])
def test_invalid_evidence_is_rejected(packet, name, evidence, status):
    conn = connect(':memory:')
    setup(conn, packet)
    with pytest.raises(LedgerError):
        record_check(conn, RequiredCheck(name=name, evidence_ids=evidence, status=status),
                     attempt_id='att-invalid', expected_revision=1, **SCOPE)


def test_weather_timeout_or_empty_data_cannot_satisfy_check(packet):
    conn = connect(':memory:')
    setup(conn, packet)
    failed = weather(conn)
    with pytest.raises(LedgerError):
        record_check(conn, RequiredCheck(name='WEATHER', status='SATISFIED', evidence_ids=[failed.evidence_id]),
                     attempt_id='att-false-success', expected_revision=1, **SCOPE)


def test_policy_success_needs_future_semantic_verifier(packet):
    conn = connect(':memory:')
    setup(conn, packet)
    current = get_check(conn, name='POLICY_COVERAGE', **SCOPE)
    with pytest.raises(LedgerError):
        record_check(conn, RequiredCheck(name='POLICY_COVERAGE', status='SATISFIED', evidence_ids=current.check.evidence_ids),
                     attempt_id='att-false-policy', expected_revision=1, questions=current.questions, **SCOPE)


def test_questions_must_match_check_and_same_run_source(packet):
    conn = connect(':memory:')
    setup(conn, packet)
    current = get_check(conn, name='POLICY_COVERAGE', **SCOPE)
    question = current.questions[0]
    check = RequiredCheck(name='POLICY_COVERAGE', status='UNRESOLVED', evidence_ids=current.check.evidence_ids)
    bad = question.model_copy(update={'check_name': 'POLICY_DEDUCTIBLE'})
    with pytest.raises(LedgerError):
        record_check(conn, check, attempt_id='att-question-1', expected_revision=1, questions=[bad], **SCOPE)
    changed = question.excerpts[0].model_copy(update={'text': 'Unsupported changed excerpt'})
    bad = question.model_copy(update={'excerpts': [changed]})
    with pytest.raises(LedgerError):
        record_check(conn, check, attempt_id='att-question-2', expected_revision=1, questions=[bad], **SCOPE)


def test_unknown_scope_and_forged_supersession_rejected(packet):
    conn = connect(':memory:')
    setup(conn, packet)
    with pytest.raises(LedgerNotFound):
        get_check(conn, case_id='wrong-case', run_id=SCOPE['run_id'], name='WEATHER')
    check = RequiredCheck(name='WEATHER', superseded_attempt_ids=['invented'])
    with pytest.raises(LedgerError):
        record_check(conn, check, attempt_id='att-forged', expected_revision=1, **SCOPE)


def test_other_run_weather_evidence_cannot_resolve_this_check(packet):
    conn = connect(':memory:')
    setup(conn, packet)
    other = dict(case_id='case-other', run_id='run-other')
    create_run(conn, packet, **other)
    data = json.loads((FIX / 'contracts/ToolResult__weather_timeout.json').read_text())
    tool = ToolResult.model_validate({**data, 'status': 'OK', 'data': {'gust': 30}, 'error': None, 'evidence_id': 'ev_other_weather'})
    entry = record_tool_result(conn, tool, query_or_check='incident wind', **other)
    with pytest.raises(LedgerNotFound):
        record_check(conn, RequiredCheck(name='WEATHER', status='SATISFIED', evidence_ids=[entry.evidence_id]),
                     attempt_id='att-wrong-run', expected_revision=1, **SCOPE)


def test_saved_record_scope_and_question_binding_are_revalidated(packet):
    conn = connect(':memory:')
    setup(conn, packet)
    record = get_check(conn, name='POLICY_COVERAGE', **SCOPE)
    wrong_scope = record.model_copy(update={'run_id': 'wrong-run'})
    conn.execute('UPDATE required_checks SET record_json=? WHERE name=?', (wrong_scope.model_dump_json(), 'POLICY_COVERAGE'))
    with pytest.raises(LedgerError):
        get_check(conn, name='POLICY_COVERAGE', **SCOPE)
    bad_question = record.questions[0].model_copy(update={'excerpts': [record.questions[0].excerpts[0].model_copy(update={'text': 'Changed'})]})
    changed = record.model_copy(update={'questions': [bad_question]})
    conn.execute('UPDATE required_checks SET record_json=? WHERE name=?', (changed.model_dump_json(), 'POLICY_COVERAGE'))
    with pytest.raises(LedgerError):
        get_check(conn, name='POLICY_COVERAGE', **SCOPE)


def test_explicit_missing_passage_is_saved_as_current_gap(packet):
    conn = connect(':memory:')
    setup(conn, packet)
    question = PolicyQuestionResult(check_name='POLICY_DEDUCTIBLE', query='deductible amount',
                                    chunk_ids=[], excerpts=[], gap='No amount appears in the policy form')
    saved = record_check(conn, RequiredCheck(name='POLICY_DEDUCTIBLE', status='UNRESOLVED', note=question.gap),
                         attempt_id='att-gap', expected_revision=1, questions=[question], **SCOPE)
    assert get_check(conn, name='POLICY_DEDUCTIBLE', **SCOPE) == saved
    assert saved.questions[0].gap and not saved.check.evidence_ids


def test_legacy_packet_without_question_map_stays_unresolved(packet):
    conn = connect(':memory:')
    legacy = build_packet(ClaimInput.model_validate_json((FIX / 'contracts/ClaimInput__structured_ready.json').read_text()), packet.policy_chunks)
    create_run(conn, legacy, **SCOPE)
    records = initialize_checks(conn, **SCOPE)
    assert all(r.check.status == 'UNRESOLVED' for r in records if r.check.name.startswith('POLICY_'))


def test_initialization_rolls_back_on_invalid_question_binding(packet):
    conn = connect(':memory:')
    attempt = packet.tool_attempts[1]
    selections = attempt.provenance['selections']
    bad = {**selections[0], 'check_name': 'POLICY_DEDUCTIBLE', 'excerpts': [{**selections[0]['excerpts'][0], 'text': 'wrong'}]}
    changed = attempt.model_copy(update={'provenance': {**attempt.provenance, 'selections': [bad]}})
    invalid = packet.model_copy(update={'tool_attempts': [packet.tool_attempts[0], changed]})
    invalid = invalid.model_copy(update={'packet_hash': _hash(invalid)})
    create_run(conn, invalid, **SCOPE)
    with pytest.raises(LedgerError):
        initialize_checks(conn, **SCOPE)
    assert conn.execute('SELECT COUNT(*) FROM required_checks').fetchone()[0] == 0

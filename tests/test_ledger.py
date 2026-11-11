"""Append-only evidence survives restart and never resolves outside its run."""
import json
from pathlib import Path

import pytest

from adjudicator.contracts.enums import WorkflowMode
from adjudicator.contracts.schemas import ClaimInput, Finding, PolicyCitation, ToolResult
from adjudicator.llm.client import FakeModelClient, ModelReply
from adjudicator.storage.db import connect
from adjudicator.storage.ledger import (
    LedgerConflict, LedgerError, LedgerNotFound, append_evidence, create_run,
    get_evidence, list_evidence, load_packet, load_result, record_tool_result, save_result,
)
from adjudicator.workflows.baseline import _hash, build_packet, run_baseline

ROOT = Path(__file__).parent / 'fixtures'
SCOPE = dict(case_id='case-ledger', run_id='run-ledger')


@pytest.fixture
def packet():
    from pydantic import TypeAdapter
    from adjudicator.contracts.schemas import PolicyChunk
    claim = ClaimInput.model_validate_json((ROOT / 'contracts/ClaimInput__structured_ready.json').read_text())
    chunks = TypeAdapter(list[PolicyChunk]).validate_json((ROOT / 'policy_chunks_synthetic.json').read_text())
    return build_packet(claim, chunks)


def result(packet, **scope):
    reply = ModelReply(ok=True, model_id='fake-model', content=json.dumps(dict(
        proposed_outcome='READY_FOR_REVIEW', findings=[dict(category='ARITHMETIC', summary='Invoice reconciles', evidence_ids=['ev_arith'])], unresolved_issues=[])))
    return run_baseline(packet, FakeModelClient([reply]), **(scope or SCOPE))


def test_restart_preserves_packet_entries_and_result(tmp_path, packet):
    path = tmp_path / 'ledger.sqlite3'
    conn = connect(path)
    create_run(conn, packet, **SCOPE)
    saved = save_result(conn, result(packet))
    conn.close()
    conn = connect(path)
    assert load_packet(conn, **SCOPE) == packet
    assert load_result(conn, **SCOPE) == saved
    entries = list_evidence(conn, **SCOPE)
    assert len(entries) == len(packet.evidence)
    for original in packet.evidence:
        actual = get_evidence(conn, evidence_id=original.evidence_id, **SCOPE)
        assert actual == original.model_copy(update=SCOPE)
    for finding in saved.findings:
        for eid in finding.evidence_ids:
            assert get_evidence(conn, evidence_id=eid, **SCOPE).run_id == SCOPE['run_id']


def test_run_isolation_and_immutable_replay(packet):
    conn = connect(':memory:')
    original = packet.model_dump_json()
    create_run(conn, packet, **SCOPE)
    create_run(conn, packet, **SCOPE)
    other = dict(case_id='case-other', run_id='run-other')
    create_run(conn, packet, **other)
    entry = get_evidence(conn, evidence_id='ev_arith', **SCOPE)
    assert append_evidence(conn, entry) == entry
    with pytest.raises(LedgerConflict):
        append_evidence(conn, entry.model_copy(update={'payload': {'changed': True}}))
    for bad in (dict(case_id='case-other', run_id='run-ledger'), dict(case_id='case-ledger', run_id='run-other')):
        with pytest.raises(LedgerNotFound):
            get_evidence(conn, evidence_id='ev_arith', **bad)
    assert get_evidence(conn, evidence_id='ev_arith', **other).case_id == 'case-other'
    assert packet.model_dump_json() == original


def test_run_reuse_conflicts_on_case_mode_and_packet(packet):
    conn = connect(':memory:')
    create_run(conn, packet, **SCOPE)
    with pytest.raises(LedgerConflict):
        create_run(conn, packet, case_id='another-case', run_id=SCOPE['run_id'])
    with pytest.raises(LedgerConflict):
        create_run(conn, packet, workflow_mode=WorkflowMode.FIXED_SEQUENCE_CONTROL, **SCOPE)
    changed = packet.model_copy(update={'claim_view': {**packet.claim_view, 'narrative': 'Changed synthetic facts'}})
    changed = changed.model_copy(update={'packet_hash': _hash(changed)})
    with pytest.raises(LedgerConflict):
        create_run(conn, changed, **SCOPE)
    assert load_packet(conn, **SCOPE) == packet


def test_bad_packet_rejected_without_partial_run(packet):
    conn = connect(':memory:')
    invalid = packet.model_copy(update={'evidence': [*packet.evidence, packet.evidence[0]]})
    invalid = invalid.model_copy(update={'packet_hash': _hash(invalid)})
    with pytest.raises(LedgerError):
        create_run(conn, invalid, **SCOPE)
    assert conn.execute('SELECT COUNT(*) FROM evidence_runs').fetchone()[0] == 0
    assert conn.execute('SELECT COUNT(*) FROM evidence_ledger').fetchone()[0] == 0
    tampered = packet.model_copy(update={'packet_hash': '0' * 64})
    with pytest.raises(ValueError):
        create_run(conn, tampered, **SCOPE)


@pytest.mark.parametrize('change', [
    {'case_id': 'wrong-case'}, {'run_id': 'wrong-prep'}, {'source_ref': 'wrong-source'},
    {'payload': {'wrong': 'arithmetic'}},
])
def test_initial_arithmetic_binding_is_verified(packet, change):
    conn = connect(':memory:')
    entries = [packet.evidence[0].model_copy(update=change), *packet.evidence[1:]]
    bad = packet.model_copy(update={'evidence': entries})
    bad = bad.model_copy(update={'packet_hash': _hash(bad)})
    with pytest.raises(LedgerError):
        create_run(conn, bad, **SCOPE)
    assert conn.execute('SELECT COUNT(*) FROM evidence_runs').fetchone()[0] == 0


def test_initial_policy_binding_requires_each_matching_chunk(packet):
    conn = connect(':memory:')
    entry = packet.evidence[1]
    bad = packet.model_copy(update={'evidence': [packet.evidence[0], entry,
                                               entry.model_copy(update={'evidence_id': 'ev_duplicate_chunk'})]})
    bad = bad.model_copy(update={'packet_hash': _hash(bad)})
    with pytest.raises(LedgerError):
        create_run(conn, bad, **SCOPE)


def test_seed_transaction_rolls_back_on_database_failure(packet):
    conn = connect(':memory:')
    conn.execute("CREATE TRIGGER fail_seed BEFORE INSERT ON evidence_ledger BEGIN SELECT RAISE(ABORT, 'test failure'); END")
    import sqlite3
    with pytest.raises(sqlite3.IntegrityError):
        create_run(conn, packet, **SCOPE)
    assert conn.execute('SELECT COUNT(*) FROM evidence_runs').fetchone()[0] == 0


def test_database_foreign_key_rejects_cross_case_entry(packet):
    import sqlite3
    conn = connect(':memory:')
    create_run(conn, packet, **SCOPE)
    entry = packet.evidence[0].model_copy(update={'case_id': 'wrong-case', 'run_id': SCOPE['run_id']})
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute('INSERT INTO evidence_ledger VALUES (?,?,?,?)',
                     (entry.case_id, entry.run_id, entry.evidence_id, entry.model_dump_json()))


@pytest.mark.parametrize('name', ['weather_no_data', 'weather_timeout'])
def test_failed_weather_keeps_status_provenance_and_stable_id(packet, name):
    conn = connect(':memory:')
    create_run(conn, packet, **SCOPE)
    tool = ToolResult.model_validate_json((ROOT / f'contracts/ToolResult__{name}.json').read_text())
    entry = record_tool_result(conn, tool, query_or_check='incident wind window', **SCOPE)
    assert entry.kind == 'WEATHER_CONTEXT' and entry.status == tool.status
    assert entry.provenance_mode == tool.provenance_mode and entry.payload['provenance'] == tool.provenance
    assert entry.payload['error'] == tool.error and entry.payload['attempt_id'] == tool.attempt_id
    assert entry.created_at == tool.completed_at and entry.limitations == tool.limitations
    assert record_tool_result(conn, tool, query_or_check='incident wind window', **SCOPE) == entry
    assert get_evidence(conn, evidence_id=entry.evidence_id, **SCOPE) == entry


def test_weather_success_is_scoped_and_not_model_interpretation(packet):
    conn = connect(':memory:')
    create_run(conn, packet, **SCOPE)
    other = dict(case_id='case-other', run_id='run-other')
    create_run(conn, packet, **other)
    template = ToolResult.model_validate_json((ROOT / 'contracts/ToolResult__weather_no_data.json').read_text())
    tool = ToolResult.model_validate({**template.model_dump(), 'status': 'OK', 'error': None,
                                     'evidence_id': 'ev_wind_test', 'data': {'gust': 30}, 'provenance_mode': 'REPLAYED'})
    entry = record_tool_result(conn, tool, query_or_check='incident wind window', **SCOPE)
    assert entry.evidence_id == 'ev_wind_test' and entry.payload['data'] == tool.data
    assert entry.provenance_mode == 'REPLAYED'
    assert all(e.evidence_id != entry.evidence_id for e in list_evidence(conn, **other))
    with pytest.raises(LedgerError):
        record_tool_result(conn, tool.model_copy(update={'tool_name': 'shell'}), query_or_check='bad tool', **SCOPE)


def test_result_scope_hash_mode_and_references_are_checked(packet):
    conn = connect(':memory:')
    create_run(conn, packet, **SCOPE)
    good = result(packet)
    for change in ({'packet_hash': '0' * 64}, {'workflow_mode': WorkflowMode.FIXED_SEQUENCE_CONTROL},
                   {'case_id': 'wrong-case'}, {'run_id': 'wrong-run'},
                   {'arithmetic': good.arithmetic.model_copy(update={'status': 'UNRESOLVED'})},
                   {'findings': [Finding(finding_id='bad', category='INFO_GAP', summary='Unknown', evidence_ids=['ev_missing'])]}):
        with pytest.raises(LedgerError):
            save_result(conn, good.model_copy(update=change))
    with pytest.raises(LedgerNotFound):
        load_result(conn, **SCOPE)
    assert save_result(conn, good) == good
    assert save_result(conn, good) == good
    with pytest.raises(LedgerConflict):
        save_result(conn, good.model_copy(update={'unresolved_issues': ['changed']}))


def test_citation_must_reference_finding_evidence_in_current_run(packet):
    conn = connect(':memory:')
    create_run(conn, packet, **SCOPE)
    good = result(packet)
    chunk = packet.policy_chunks[0]
    citation = PolicyCitation(evidence_id='ev_missing', policy_id=chunk.policy_id, policy_version=chunk.policy_version,
                              page_number=chunk.page_number, chunk_id=chunk.chunk_id, excerpt=chunk.text[:50])
    finding = good.findings[0].model_copy(update={'citations': [citation]})
    with pytest.raises(LedgerError):
        save_result(conn, good.model_copy(update={'findings': [finding]}))
    policy_id = packet.evidence[1].evidence_id
    citation = citation.model_copy(update={'evidence_id': policy_id})
    finding = finding.model_copy(update={'citations': [citation]})
    with pytest.raises(LedgerError):
        save_result(conn, good.model_copy(update={'findings': [finding]}))


def test_unregistered_scope_and_corrupt_stored_bindings_fail_closed(packet):
    conn = connect(':memory:')
    entry = packet.evidence[0].model_copy(update=SCOPE)
    with pytest.raises(LedgerNotFound):
        append_evidence(conn, entry)
    with pytest.raises(LedgerNotFound):
        list_evidence(conn, **SCOPE)
    create_run(conn, packet, **SCOPE)
    changed = entry.model_copy(update={'case_id': 'wrong-case'})
    conn.execute('UPDATE evidence_ledger SET entry_json=? WHERE evidence_id=?', (changed.model_dump_json(), entry.evidence_id))
    with pytest.raises(LedgerError):
        get_evidence(conn, evidence_id=entry.evidence_id, **SCOPE)
    conn.execute('UPDATE evidence_runs SET packet_json=?', (packet.model_copy(update={'packet_hash': '0' * 64}).model_dump_json(),))
    with pytest.raises(LedgerError):
        load_packet(conn, **SCOPE)


def test_corrupt_saved_result_scope_is_rejected(packet):
    conn = connect(':memory:')
    create_run(conn, packet, **SCOPE)
    saved = save_result(conn, result(packet))
    conn.execute('UPDATE evidence_runs SET result_json=?', (saved.model_copy(update={'case_id': 'wrong-case'}).model_dump_json(),))
    with pytest.raises(LedgerError):
        load_result(conn, **SCOPE)

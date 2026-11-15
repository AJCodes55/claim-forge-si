"""Append-only run-scoped source evidence; model interpretation stays in the result."""

import hashlib
import json
import sqlite3
from adjudicator.storage.execution import assert_execution_write

from pydantic import TypeAdapter

from adjudicator.contracts.enums import WorkflowMode
from adjudicator.contracts.schemas import EvidenceEntry, EvidencePacket, Id, InvestigationResult, ToolResult
from adjudicator.storage.db import transaction
from adjudicator.workflows.baseline import verify_seal


class LedgerError(ValueError):
    pass


class LedgerConflict(LedgerError):
    pass


class LedgerNotFound(LedgerError):
    pass


def _canonical(value) -> str:
    return json.dumps(value.model_dump(mode='json'), sort_keys=True, separators=(',', ':'))


def _run(conn, case_id: str, run_id: str):
    row = conn.execute('SELECT source_case_id, packet_hash, workflow_mode, packet_json, result_json '
                       'FROM evidence_runs WHERE case_id=? AND run_id=?', (case_id, run_id)).fetchone()
    if row is None:
        raise LedgerNotFound('evidence run not found')
    return row


def _packet(row) -> EvidencePacket:
    try:
        packet = EvidencePacket.model_validate_json(row[3])
        verify_seal(packet)
    except ValueError as exc:
        raise LedgerError('stored packet is invalid or its seal does not match') from exc
    if (packet.source_case_id, packet.packet_hash) != (row[0], row[1]):
        raise LedgerError('stored packet does not match its run lineage')
    return packet


def _seed_entries(packet: EvidencePacket, case_id: str, run_id: str) -> list[EvidenceEntry]:
    verify_seal(packet)
    seen = set()
    chunks = {chunk.chunk_id: chunk for chunk in packet.policy_chunks}
    seen_chunks = set()
    if len(chunks) != len(packet.policy_chunks):
        raise LedgerError('initial policy chunks have duplicate IDs')
    arithmetic = 0
    for entry in packet.evidence:
        if entry.evidence_id in seen or entry.case_id != packet.source_case_id or entry.run_id != f'prep-{packet.source_case_id}':
            raise LedgerError('initial evidence has duplicate IDs or invalid preparation scope')
        seen.add(entry.evidence_id)
        if entry.kind == 'DERIVED_ARITHMETIC':
            arithmetic += 1
            if entry.source_ref != 'tools.arithmetic' or entry.payload != packet.arithmetic.model_dump(mode='json'):
                raise LedgerError('initial arithmetic evidence does not match the packet')
        elif entry.kind == 'POLICY_EXCERPT':
            chunk = chunks.get(entry.payload.get('chunk_id'))
            if chunk is None or (chunk.policy_id, chunk.policy_version) != (packet.policy_id, packet.policy_version):
                raise LedgerError('initial policy evidence has no matching policy chunk')
            expected = {'chunk_id': chunk.chunk_id, 'page_number': chunk.page_number, 'section': chunk.section, 'text': chunk.text}
            source = f'{chunk.policy_id}@{chunk.policy_version}#p{chunk.page_number}'
            if (chunk.chunk_id in seen_chunks or entry.source_ref != source or
                    any(entry.payload.get(key) != value for key, value in expected.items())):
                raise LedgerError('initial policy evidence does not match its source chunk')
            seen_chunks.add(chunk.chunk_id)
        elif entry.kind == 'DECLARATIONS':
            if entry.evidence_id != 'ev_decl' or entry.source_ref != 'intake.declarations':
                raise LedgerError('initial declarations evidence is malformed')
        else:
            raise LedgerError('initial packet may contain only arithmetic, declarations and policy evidence')
    if arithmetic != 1 or seen_chunks != chunks.keys():
        raise LedgerError('initial packet evidence is incomplete')
    return [entry.model_copy(update={'case_id': case_id, 'run_id': run_id}) for entry in packet.evidence]


def create_run(conn: sqlite3.Connection, packet: EvidencePacket, *, case_id: str, run_id: str,
               workflow_mode: WorkflowMode = WorkflowMode.ONE_PASS_BASELINE) -> None:
    case_id, run_id = TypeAdapter(Id).validate_python(case_id), TypeAdapter(Id).validate_python(run_id)
    mode = WorkflowMode(workflow_mode)
    packet = EvidencePacket.model_validate(packet.model_dump())
    entries = _seed_entries(packet, case_id, run_id)
    with transaction(conn):
        prior = conn.execute('SELECT case_id, packet_json, workflow_mode FROM evidence_runs WHERE run_id=?', (run_id,)).fetchone()
        if prior is not None:
            if prior != (case_id, packet.model_dump_json(), mode.value):
                raise LedgerConflict('run ID is already bound to different content or scope')
            return
        conn.execute('INSERT INTO evidence_runs VALUES (?,?,?,?,?,?,NULL)',
                     (run_id, case_id, packet.source_case_id, packet.packet_hash, mode.value, packet.model_dump_json()))
        for entry in entries:
            _append(conn, entry)


def _append(conn, entry: EvidenceEntry) -> EvidenceEntry:
    assert_execution_write(conn, entry.case_id, entry.run_id)
    _run(conn, entry.case_id, entry.run_id)
    row = conn.execute('SELECT entry_json FROM evidence_ledger WHERE case_id=? AND run_id=? AND evidence_id=?',
                       (entry.case_id, entry.run_id, entry.evidence_id)).fetchone()
    if row is not None:
        if row[0] != _canonical(entry):
            raise LedgerConflict('evidence ID is already bound to different content')
        return entry
    conn.execute('INSERT INTO evidence_ledger VALUES (?,?,?,?)',
                 (entry.case_id, entry.run_id, entry.evidence_id, _canonical(entry)))
    return entry


def append_evidence(conn: sqlite3.Connection, entry: EvidenceEntry) -> EvidenceEntry:
    entry = EvidenceEntry.model_validate(entry.model_dump())
    with transaction(conn):
        return _append(conn, entry)


def get_evidence(conn: sqlite3.Connection, *, case_id: str, run_id: str, evidence_id: str) -> EvidenceEntry:
    _run(conn, case_id, run_id)
    row = conn.execute('SELECT entry_json FROM evidence_ledger WHERE case_id=? AND run_id=? AND evidence_id=?',
                       (case_id, run_id, evidence_id)).fetchone()
    if row is None:
        raise LedgerNotFound('evidence not found')
    entry = EvidenceEntry.model_validate_json(row[0])
    if (entry.case_id, entry.run_id, entry.evidence_id) != (case_id, run_id, evidence_id):
        raise LedgerError('stored evidence does not match its scope')
    return entry


def list_evidence(conn: sqlite3.Connection, *, case_id: str, run_id: str) -> list[EvidenceEntry]:
    _run(conn, case_id, run_id)
    rows = conn.execute('SELECT evidence_id FROM evidence_ledger WHERE case_id=? AND run_id=? ORDER BY evidence_id',
                        (case_id, run_id)).fetchall()
    return [get_evidence(conn, case_id=case_id, run_id=run_id, evidence_id=row[0]) for row in rows]


def load_packet(conn: sqlite3.Connection, *, case_id: str, run_id: str) -> EvidencePacket:
    return _packet(_run(conn, case_id, run_id))


def _validate_result(conn, result: InvestigationResult) -> None:
    row = _run(conn, result.case_id, result.run_id)
    packet = _packet(row)
    if (result.packet_hash, result.workflow_mode.value) != (row[1], row[2]):
        raise LedgerError('result does not match its run packet or mode')
    if result.arithmetic != packet.arithmetic:
        raise LedgerError('result arithmetic does not match the sealed packet')
    for finding in result.findings:
        for evidence_id in finding.evidence_ids:
            get_evidence(conn, case_id=result.case_id, run_id=result.run_id, evidence_id=evidence_id)
        for citation in finding.citations:
            if citation.evidence_id not in finding.evidence_ids:
                raise LedgerError('citation is not among its finding evidence references')
            get_evidence(conn, case_id=result.case_id, run_id=result.run_id, evidence_id=citation.evidence_id)
    # Assessment storage uses ledger reads; defer its import until the modules are initialized.
    from adjudicator.storage.assessments import validate_result_assessments
    validate_result_assessments(conn, result)


def save_result(conn: sqlite3.Connection, result: InvestigationResult) -> InvestigationResult:
    result = InvestigationResult.model_validate(result.model_dump())
    with transaction(conn):
        _save_result(conn, result)
    return result


def _save_result(conn, result: InvestigationResult) -> None:
    """Caller owns the transaction, allowing the case review gate to commit with its result."""
    assert_execution_write(conn, result.case_id, result.run_id)
    _validate_result(conn, result)
    prior = _run(conn, result.case_id, result.run_id)[4]
    if prior is not None and prior != _canonical(result):
        raise LedgerConflict('a different result is already saved for this run')
    conn.execute('UPDATE evidence_runs SET result_json=? WHERE case_id=? AND run_id=?',
                 (_canonical(result), result.case_id, result.run_id))


def load_result(conn: sqlite3.Connection, *, case_id: str, run_id: str) -> InvestigationResult:
    row = _run(conn, case_id, run_id)
    if row[4] is None:
        raise LedgerNotFound('run result not found')
    result = InvestigationResult.model_validate_json(row[4])
    if (result.case_id, result.run_id) != (case_id, run_id):
        raise LedgerError('stored result does not match its scope')
    _validate_result(conn, result)
    return result


def record_tool_result(conn: sqlite3.Connection, tool: ToolResult, *, case_id: str, run_id: str,
                       query_or_check: str) -> EvidenceEntry:
    tool = ToolResult.model_validate(tool.model_dump())
    if tool.tool_name != 'weather':
        raise LedgerError('only the validated weather adapter is supported')
    # A failed response may lack an evidence ID; attempt identity keeps replay stable and retries distinct.
    eid = tool.evidence_id or 'ev_wx_' + hashlib.sha256(tool.attempt_id.encode()).hexdigest()[:24]
    entry = EvidenceEntry(evidence_id=eid, case_id=case_id, run_id=run_id, kind='WEATHER_CONTEXT',
        source_ref=tool.provenance.get('source_version') or 'weather-adapter', query_or_check=query_or_check,
        status=tool.status, provenance_mode=tool.provenance_mode, limitations=tool.limitations,
        created_at=tool.completed_at, payload={
            'data': tool.data, 'provenance': tool.provenance, 'error': tool.error, 'attempt_id': tool.attempt_id,
            'started_at': tool.started_at.isoformat(), 'completed_at': tool.completed_at.isoformat(), 'latency_ms': tool.latency_ms})
    return append_evidence(conn, entry)

"""Run-scoped check history; latest revisions supersede attempts without deleting evidence."""
import json
import sqlite3
from typing import get_args

from pydantic import TypeAdapter

from adjudicator.contracts.schemas import (
    CheckName, Id, PolicyQuestionResult, RequiredCheck, RequiredCheckRecord, utcnow,
)
from adjudicator.storage.db import transaction
from adjudicator.storage.ledger import LedgerConflict, LedgerError, LedgerNotFound, get_evidence, list_evidence, load_packet

CHECK_NAMES = get_args(CheckName)


def _name(name: str) -> str:
    return TypeAdapter(CheckName).validate_python(name)


def _record(row, case_id, run_id, name) -> RequiredCheckRecord:
    record = RequiredCheckRecord.model_validate_json(row[2])
    if (record.case_id, record.run_id, record.check.name, record.revision, record.attempt_id) != (case_id, run_id, name, row[0], row[1]):
        raise LedgerError('stored required check does not match its scope or revision')
    return record


def get_check(conn: sqlite3.Connection, *, case_id: str, run_id: str, name: str) -> RequiredCheckRecord:
    load_packet(conn, case_id=case_id, run_id=run_id)
    name = _name(name)
    row = conn.execute('SELECT revision, attempt_id, record_json FROM required_checks '
                       'WHERE case_id=? AND run_id=? AND name=? ORDER BY revision DESC LIMIT 1',
                       (case_id, run_id, name)).fetchone()
    if row is None:
        raise LedgerNotFound('required check not found')
    record = _record(row, case_id, run_id, name)
    _validate(conn, record.check, record.questions, case_id, run_id)
    return record


def list_checks(conn: sqlite3.Connection, *, case_id: str, run_id: str) -> list[RequiredCheckRecord]:
    return [get_check(conn, case_id=case_id, run_id=run_id, name=name) for name in CHECK_NAMES]


def list_check_history(conn: sqlite3.Connection, *, case_id: str, run_id: str, name: str) -> list[RequiredCheckRecord]:
    get_check(conn, case_id=case_id, run_id=run_id, name=name)
    rows = conn.execute('SELECT revision, attempt_id, record_json FROM required_checks '
                        'WHERE case_id=? AND run_id=? AND name=? ORDER BY revision', (case_id, run_id, name)).fetchall()
    records = [_record(row, case_id, run_id, name) for row in rows]
    for record in records:
        _validate(conn, record.check, record.questions, case_id, run_id)
    return records


def _validate(conn, check, questions, case_id, run_id):
    entries = [get_evidence(conn, case_id=case_id, run_id=run_id, evidence_id=eid) for eid in check.evidence_ids]
    kind = {'ARITHMETIC': 'DERIVED_ARITHMETIC', 'WEATHER': 'WEATHER_CONTEXT'}.get(check.name, 'POLICY_EXCERPT')
    if len(set(check.evidence_ids)) != len(check.evidence_ids) or any(entry.kind != kind for entry in entries):
        raise LedgerError('required check references duplicate evidence or the wrong evidence kind')
    if check.status == 'SATISFIED':
        if check.name.startswith('POLICY_'):
            raise LedgerError('policy support verification is not implemented; retrieval cannot satisfy a policy check')
        if not entries or any(entry.status != 'OK' for entry in entries):
            raise LedgerError('a satisfied check requires usable successful evidence')
        if check.name == 'WEATHER' and any(not entry.payload.get('data') for entry in entries):
            raise LedgerError('a satisfied weather check requires usable context')
        if check.name == 'ARITHMETIC' and any(entry.payload.get('unresolved') or not entry.payload.get('checks') for entry in entries):
            raise LedgerError('a satisfied arithmetic check cannot contain unresolved calculations')
    _validate_questions(conn, check, questions, entries, case_id, run_id)


def _validate_questions(conn, check, questions, entries, case_id, run_id):
    packet = load_packet(conn, case_id=case_id, run_id=run_id)
    by_chunk = {entry.payload.get('chunk_id'): entry for entry in entries}
    for question in questions:
        if question.check_name != check.name:
            raise LedgerError('retrieval question belongs to a different required check')
        for chunk in question.excerpts:
            entry = by_chunk.get(chunk.chunk_id)
            if entry is None or (chunk.policy_id, chunk.policy_version) != (packet.policy_id, packet.policy_version):
                raise LedgerError('retrieval question has no matching source evidence in this check')
            expected = dict(chunk_id=chunk.chunk_id, page_number=chunk.page_number, section=chunk.section, text=chunk.text)
            if entry.source_ref != f'{chunk.policy_id}@{chunk.policy_version}#p{chunk.page_number}' or any(entry.payload.get(k) != v for k, v in expected.items()):
                raise LedgerError('retrieval question does not match its scoped source excerpt')


def _insert(conn, record):
    conn.execute('INSERT INTO required_checks VALUES (?,?,?,?,?,?)',
                 (record.case_id, record.run_id, record.check.name, record.revision, record.attempt_id,
                  json.dumps(record.model_dump(mode='json'), sort_keys=True, separators=(',', ':'))))


def _initial(conn, packet, entries, name, case_id, run_id):
    questions = [PolicyQuestionResult.model_validate(q) for attempt in packet.tool_attempts
                 if attempt.tool_name == 'policy_retrieval' for q in attempt.provenance.get('selections', [])
                 if q.get('check_name') == name]
    status, note, attempt_id, evidence_ids = 'UNRESOLVED', 'Policy passage availability is untracked; support verification is pending.', None, []
    if name == 'ARITHMETIC':
        status = 'UNRESOLVED' if packet.arithmetic.unresolved else 'SATISFIED'
        note = '; '.join(packet.arithmetic.unresolved) or 'Deterministic invoice check completed; materiality is assessed separately.'
        evidence_ids = [entry.evidence_id for entry in entries if entry.kind == 'DERIVED_ARITHMETIC']
        attempt_id = next((a.attempt_id for a in packet.tool_attempts if a.tool_name == 'arithmetic'), None)
    elif name == 'WEATHER':
        status, note = 'PENDING', 'Weather has not been attempted in this run.'
    elif questions:
        ids = {cid for question in questions for cid in question.chunk_ids}
        evidence_ids = [e.evidence_id for e in entries if e.kind == 'POLICY_EXCERPT' and e.payload.get('chunk_id') in ids]
        gaps = [q.gap for q in questions if q.gap]
        note = '; '.join(gaps) if gaps else 'Policy passages retrieved; semantic support verification is pending.'
        attempt_id = next((a.attempt_id for a in packet.tool_attempts if a.tool_name == 'policy_retrieval'), None)
    check = RequiredCheck(name=name, status=status, evidence_ids=evidence_ids, note=note)
    _validate(conn, check, questions, case_id, run_id)
    return RequiredCheckRecord(case_id=case_id, run_id=run_id, revision=1, attempt_id=attempt_id,
                               check=check, questions=questions, recorded_at=utcnow())


def initialize_checks(conn: sqlite3.Connection, *, case_id: str, run_id: str) -> list[RequiredCheckRecord]:
    with transaction(conn):
        packet = load_packet(conn, case_id=case_id, run_id=run_id)
        existing = conn.execute('SELECT COUNT(DISTINCT name) FROM required_checks WHERE case_id=? AND run_id=?', (case_id, run_id)).fetchone()[0]
        if existing:
            if existing != len(CHECK_NAMES):
                raise LedgerError('required-check registry is incomplete')
            return list_checks(conn, case_id=case_id, run_id=run_id)
        entries = list_evidence(conn, case_id=case_id, run_id=run_id)
        for name in CHECK_NAMES:
            _insert(conn, _initial(conn, packet, entries, name, case_id, run_id))
        return list_checks(conn, case_id=case_id, run_id=run_id)


def record_check(conn: sqlite3.Connection, check: RequiredCheck, *, case_id: str, run_id: str,
                 attempt_id: str, expected_revision: int, questions=()) -> RequiredCheckRecord:
    check = RequiredCheck.model_validate(check.model_dump())
    attempt_id = TypeAdapter(Id).validate_python(attempt_id)
    questions = [PolicyQuestionResult.model_validate(q.model_dump() if isinstance(q, PolicyQuestionResult) else q) for q in questions]
    if type(expected_revision) is not int or expected_revision < 1 or check.superseded_attempt_ids:
        raise LedgerError('expected revision must be positive; supersession is computed by the registry')
    with transaction(conn):
        current = get_check(conn, case_id=case_id, run_id=run_id, name=check.name)
        prior = conn.execute('SELECT revision, attempt_id, record_json FROM required_checks '
                             'WHERE case_id=? AND run_id=? AND name=? AND attempt_id=?',
                             (case_id, run_id, check.name, attempt_id)).fetchone()
        if prior is not None:
            saved = _record(prior, case_id, run_id, check.name)
            if (saved.check.model_dump(exclude={'superseded_attempt_ids'}), saved.questions) != (check.model_dump(exclude={'superseded_attempt_ids'}), questions):
                raise LedgerConflict('check attempt ID was already used with different content')
            return saved
        if expected_revision != current.revision:
            raise LedgerConflict('stale required-check revision')
        _validate(conn, check, questions, case_id, run_id)
        superseded = [*current.check.superseded_attempt_ids]
        if current.attempt_id is not None:
            superseded.append(current.attempt_id)
        updated = RequiredCheckRecord(case_id=case_id, run_id=run_id, revision=current.revision + 1,
            attempt_id=attempt_id, check=check.model_copy(update={'superseded_attempt_ids': superseded}),
            questions=questions, recorded_at=utcnow())
        _insert(conn, updated)
        return updated

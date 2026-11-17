"""Run-scoped check history; latest revisions supersede attempts without deleting evidence."""
import json
import sqlite3
from adjudicator.storage.execution import assert_execution_write
from typing import get_args

from pydantic import TypeAdapter

from adjudicator.contracts.schemas import (
    CheckName, Id, PolicyQuestionResult, RequiredCheck, RequiredCheckRecord, utcnow,
)
from adjudicator.storage.assessments import list_assessments
from adjudicator.storage.db import transaction
from adjudicator.storage.ledger import LedgerConflict, LedgerError, LedgerNotFound, get_evidence, list_evidence, load_packet

CHECK_NAMES = get_args(CheckName)
# Which supported finding categories can complete a semantic policy check (PLAN 2I).
SEMANTIC_CHECKS = {'POLICY_COVERAGE': {'COVERAGE'}, 'POLICY_EXCLUSIONS': {'EXCLUSION', 'NO_EXCLUSION'}}
DECLARATION_CHECKS = ('POLICY_PERIOD', 'POLICY_DEDUCTIBLE')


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
    kinds = {'ARITHMETIC': {'DERIVED_ARITHMETIC'}, 'WEATHER': {'WEATHER_CONTEXT'}}.get(
        check.name, {'POLICY_EXCERPT', 'DECLARATIONS'} if check.name in DECLARATION_CHECKS else {'POLICY_EXCERPT'})
    if len(set(check.evidence_ids)) != len(check.evidence_ids) or any(entry.kind not in kinds for entry in entries):
        raise LedgerError('required check references duplicate evidence or the wrong evidence kind')
    if check.status == 'SATISFIED':
        # Defense in depth: even trusted callers cannot mark a policy check done without its proof.
        if check.name.startswith('POLICY_') and not any(e.kind == 'POLICY_EXCERPT' for e in entries):
            raise LedgerError('a satisfied policy check requires its policy excerpt')
        decl = [e for e in entries if e.kind == 'DECLARATIONS']
        if check.name in DECLARATION_CHECKS and (len(decl) != 1 or (
                check.name == 'POLICY_DEDUCTIBLE' and decl[0].payload.get('deductible_all_perils') is None) or (
                check.name == 'POLICY_PERIOD' and any(decl[0].payload.get(key) is None for key in ('policy_period_start','policy_period_end')))):
            raise LedgerError('a satisfied period/deductible check requires the submitted declarations')
        if check.name in SEMANTIC_CHECKS and not any(
                a.support_status == 'SUPPORTED' and a.finding.category in SEMANTIC_CHECKS[check.name]
                and {c.evidence_id for c in a.finding.citations} <= set(check.evidence_ids)
                for a in list_assessments(conn, case_id=case_id, run_id=run_id)):
            raise LedgerError('a satisfied coverage/exclusion check requires a saved supported assessment')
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
    assert_execution_write(conn, record.case_id, record.run_id)
    conn.execute('INSERT INTO required_checks VALUES (?,?,?,?,?,?)',
                 (record.case_id, record.run_id, record.check.name, record.revision, record.attempt_id,
                  json.dumps(record.model_dump(mode='json'), sort_keys=True, separators=(',', ':'))))
    from adjudicator.storage.traces import managed_trace
    managed_trace(conn,record.case_id,record.run_id,'CHECK_RECORDED',
        refs={'evidence_refs':record.check.evidence_ids,'attempt_ref':record.attempt_id},
        check_name=record.check.name,check_status=record.check.status)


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
        if name in DECLARATION_CHECKS and evidence_ids and not gaps:
            # C3/C5 are code checks: the exact clause was retrieved and the submitted declarations hold the fact.
            decl = next((e for e in entries if e.kind == 'DECLARATIONS'), None)
            if decl is None:
                note = 'Declarations were not provided at submission.'
            elif name == 'POLICY_DEDUCTIBLE' and decl.payload.get('deductible_all_perils') is None:
                note = 'Declarations do not state a deductible amount.'
            elif name == 'POLICY_PERIOD' and any(decl.payload.get(key) is None for key in ('policy_period_start','policy_period_end')):
                note = 'Declarations do not state both policy period dates; the period check remains unresolved.'
            else:
                status, evidence_ids = 'SATISFIED', [*evidence_ids, decl.evidence_id]
                note = ('Deductible clause retrieved; declared amount ' + decl.payload['deductible_all_perils']
                        if name == 'POLICY_DEDUCTIBLE' else
                        f"Incident date {packet.claim_view['incident_local_date']} compared with declared period "
                        f"{decl.payload['policy_period_start']} to {decl.payload['policy_period_end']}; rule M2 decides materiality.")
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

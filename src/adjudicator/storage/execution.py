"""Versioned execution ownership and private call journal; no external I/O here."""
from __future__ import annotations

import math
import time
from contextlib import contextmanager
from contextvars import ContextVar

from adjudicator.contracts.schemas import ExecutionCall, ExecutionRecord
from adjudicator.ingestion.errors import Conflict

_CURRENT = ContextVar('adjudicator_execution', default=None)

MIGRATION = """
CREATE TABLE IF NOT EXISTS run_execution (
  case_id TEXT NOT NULL, run_id TEXT NOT NULL, fence INTEGER NOT NULL,
  owner TEXT NOT NULL, record_json TEXT NOT NULL,
  PRIMARY KEY(case_id,run_id),
  FOREIGN KEY(case_id,run_id) REFERENCES evidence_runs(case_id,run_id));
CREATE TABLE IF NOT EXISTS execution_calls (
  case_id TEXT NOT NULL, run_id TEXT NOT NULL, call_id TEXT NOT NULL, call_json TEXT NOT NULL,
  PRIMARY KEY(case_id,run_id,call_id),
  FOREIGN KEY(case_id,run_id) REFERENCES run_execution(case_id,run_id));
CREATE TABLE IF NOT EXISTS execution_events (
  event_id INTEGER PRIMARY KEY, case_id TEXT NOT NULL, run_id TEXT NOT NULL,
  fence INTEGER NOT NULL, event_type TEXT NOT NULL, at REAL NOT NULL,
  FOREIGN KEY(case_id,run_id) REFERENCES run_execution(case_id,run_id));
"""


def now(clock=None) -> float:
    value = (clock or time.time)()
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise Conflict('execution clock is invalid; manual recovery required')
    return float(value)


def load_execution(conn, *, case_id, run_id) -> ExecutionRecord:
    row = conn.execute('SELECT fence,owner,record_json FROM run_execution WHERE case_id=? AND run_id=?',
                       (case_id, run_id)).fetchone()
    if row is None:
        raise Conflict('run has no durable execution record; legacy recovery requires manual handling')
    try:
        record = ExecutionRecord.model_validate_json(row[2])
    except ValueError:
        raise Conflict('execution record is incompatible or corrupt; manual recovery required') from None
    if (record.case_id, record.run_id, record.fence, record.owner) != (case_id, run_id, row[0], row[1]):
        raise Conflict('execution record scope or fencing is corrupt')
    packet = conn.execute('SELECT packet_hash FROM evidence_runs WHERE case_id=? AND run_id=?',
                          (case_id, run_id)).fetchone()
    if packet is None or packet[0] != record.packet_hash:
        raise Conflict('execution record does not match its source packet')
    return record


def write_record(conn, record):
    record = ExecutionRecord.model_validate(record.model_dump())
    conn.execute('UPDATE run_execution SET fence=?,owner=?,record_json=? WHERE case_id=? AND run_id=?',
                 (record.fence, record.owner, record.model_dump_json(), record.case_id, record.run_id))


def event(conn, record, kind, at):
    # Codes only: never record prompts, source arguments, keys or hidden reasoning.
    if kind not in {'ACQUIRED', 'HEARTBEAT', 'RESERVED', 'CALL_COMPLETED', 'CALL_UNKNOWN',
                    'CHECKPOINT', 'RECOVERED', 'REVIEW', 'FAILED', 'CANCELLED'}:
        raise ValueError('invalid execution event')
    conn.execute('INSERT INTO execution_events(case_id,run_id,fence,event_type,at) VALUES (?,?,?,?,?)',
                 (record.case_id, record.run_id, record.fence, kind, at))
    from adjudicator.storage.traces import execution_trace
    execution_trace(conn, record, kind, at)


def list_calls(conn, *, case_id, run_id):
    record = load_execution(conn, case_id=case_id, run_id=run_id)
    rows = conn.execute('SELECT call_id,call_json FROM execution_calls WHERE case_id=? AND run_id=? ORDER BY rowid',
                        (case_id, run_id)).fetchall()
    calls = []
    for call_id, encoded in rows:
        try:
            call = ExecutionCall.model_validate_json(encoded)
        except ValueError:
            raise Conflict('execution call is incompatible or corrupt; manual recovery required') from None
        if (call.case_id, call.run_id, call.call_id) != (case_id, run_id, call_id) or call.fence > record.fence:
            raise Conflict('execution call scope or fencing is corrupt')
        for evidence_id in call.evidence_ids:
            if conn.execute('SELECT 1 FROM evidence_ledger WHERE case_id=? AND run_id=? AND evidence_id=?',
                            (case_id, run_id, evidence_id)).fetchone() is None:
                raise Conflict('execution call references evidence outside its run')
        calls.append(call)
    return calls


def write_call(conn, call, *, insert=False):
    call = ExecutionCall.model_validate(call.model_dump())
    if insert:
        conn.execute('INSERT INTO execution_calls VALUES (?,?,?,?)',
                     (call.case_id, call.run_id, call.call_id, call.model_dump_json()))
    else:
        conn.execute('UPDATE execution_calls SET call_json=? WHERE case_id=? AND run_id=? AND call_id=?',
                     (call.model_dump_json(), call.case_id, call.run_id, call.call_id))


@contextmanager
def execution_context(session):
    token = _CURRENT.set(session)
    try:
        yield
    finally:
        _CURRENT.reset(token)


def assert_execution_write(conn, case_id, run_id):
    """Called inside every managed evidence/check/audit/result write transaction.

    Legacy standalone engine fixtures have no execution record. Managed runs need
    the actual worker context, not merely a matching case version or run ID.
    """
    exists = conn.execute('SELECT 1 FROM run_execution WHERE case_id=? AND run_id=?', (case_id, run_id)).fetchone()
    if not exists:
        return
    session = _CURRENT.get()
    if session is None or (session.case_id, session.run_id) != (case_id, run_id):
        raise Conflict('managed run writes require current execution ownership')
    session.assert_owned(conn)


def current_session():
    return _CURRENT.get()


def execution_status(conn, *, case_id, run_id):
    """Operational summary only: never return private model responses/lease owner."""
    record = load_execution(conn, case_id=case_id, run_id=run_id)
    counters, limits = record.budget.counters, record.budget.limits
    available = None if record.budget.unknown_usage else max(0,
        limits.max_tokens - (counters.tokens_used or 0) - sum(record.budget.pending_outputs))
    return {
        'version': record.version, 'case_id': case_id, 'run_id': run_id,
        'status': record.status, 'fence': record.fence, 'stop_reason': record.budget.stop_reason,
        'heartbeat_at': record.heartbeat_at, 'lease_expires_at': record.expires_at,
        'limits': limits.model_dump(), 'counters': counters.model_dump(),
        'unknown_usage': record.budget.unknown_usage,
        'pending_output_reservations': record.budget.pending_outputs,
        'remaining': {'tool_attempts': max(0, limits.max_tool_attempts - counters.tool_attempts),
                      'replans': max(0, limits.max_replans - counters.replans),
                      'active_seconds_at_checkpoint': max(0, limits.max_active_seconds - counters.active_ms / 1000),
                      'output_allowance': available},
        'calls': [{'call_id': c.call_id, 'kind': c.kind, 'operation': c.operation,
                   'status': c.status, 'fence': c.fence, 'reserved_output': c.reserved_output,
                   'evidence_ids': c.evidence_ids, 'tool_attempt_id': c.tool_attempt_id, 'origin_run_id': c.origin_run_id}
                  for c in list_calls(conn, case_id=case_id, run_id=run_id)],
        'limitations': ['Checkpoint active time excludes any still-uncertain in-flight interval until recovery.',
                        'Output reservations do not establish a hard total input-plus-output token ceiling.',
                        'Private model responses are omitted; this is a trusted local operational interface.'],
    }


CONTINUATION_MIGRATION = """
CREATE TABLE IF NOT EXISTS continuation_requests (
  case_id TEXT NOT NULL REFERENCES cases(case_id), parent_run_id TEXT NOT NULL,
  child_run_id TEXT NOT NULL UNIQUE, review_action_id TEXT NOT NULL,
  record_json TEXT NOT NULL,
  PRIMARY KEY(case_id,review_action_id),
  FOREIGN KEY(case_id,parent_run_id) REFERENCES evidence_runs(case_id,run_id));
"""


def source_input_hash(conn, case_id):
    """Bind all validated private source fields, including exact weather arguments.

    The sealed model claim view intentionally omits precise location/time. Durable
    execution therefore needs a separate private digest to reject changed source
    rows before a later human-authorized dispatch; this is not DB authentication.
    """
    import hashlib
    from adjudicator.contracts.schemas import ClaimInput
    row = conn.execute('SELECT claim_json FROM cases WHERE case_id=?', (case_id,)).fetchone()
    if row is None:
        raise Conflict('original claim input is missing')
    try:
        claim = ClaimInput.model_validate_json(row[0])
    except ValueError:
        raise Conflict('original claim input is incompatible or corrupt') from None
    if claim.case_id != case_id:
        raise Conflict('original claim input scope is corrupt')
    return hashlib.sha256(claim.model_dump_json().encode()).hexdigest()

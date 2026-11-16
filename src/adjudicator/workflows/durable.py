"""Durable budget checkpoints and fenced calls for the persisted service path."""
from __future__ import annotations

import hashlib
import json
import uuid
from contextlib import contextmanager

from adjudicator.contracts.schemas import DurableBudgetState, ExecutionCall, ExecutionLimits, ExecutionRecord
from adjudicator.ingestion.errors import Conflict
from adjudicator.llm.client import MAX_MODEL_TEXT_CHARS
from adjudicator.ingestion.intake import _save_state, load_case
from adjudicator.storage.db import transaction
from adjudicator.storage.execution import event, list_calls, load_execution, now, source_input_hash, write_call, write_record
from adjudicator.workflows.budget import BudgetExceeded, RunBudget
from adjudicator.storage.traces import append_trace, call_trace, model_context


class ExecutionSession:
    def __init__(self, conn, record, *, clock=None, lease_seconds=30):
        if type(lease_seconds) not in (int, float) or not 1 <= lease_seconds <= 3600:
            raise ValueError('lease duration must be between one and 3600 seconds')
        self.conn, self.case_id, self.run_id = conn, record.case_id, record.run_id
        self.owner, self.fence = record.owner, record.fence
        self.clock, self.lease_seconds = clock, lease_seconds

    def assert_owned(self, conn=None):
        conn = conn if conn is not None else self.conn
        record = load_execution(conn, case_id=self.case_id, run_id=self.run_id)
        at = now(self.clock)
        case = load_case(conn, self.case_id)
        if ((record.owner, record.fence, record.status) != (self.owner, self.fence, 'ACTIVE')
                or not record.heartbeat_at <= at < record.expires_at
                or (case.run_id, case.version, case.confirmed_invoice_version, case.execution_state) !=
                   (self.run_id, record.case_version, record.invoice_version, 'INVESTIGATING')
                or case.counters != record.budget.counters):
            raise Conflict('worker lease, case version or budget checkpoint is no longer current')
        return record

    def persist(self, budget):
        with transaction(self.conn):
            record = self.assert_owned()
            at = now(self.clock)
            snapshot = budget.durable_state()
            if snapshot.limits != record.budget.limits:
                raise Conflict('saved execution limits cannot be changed by a worker')
            if record.budget.unknown_usage and not snapshot.unknown_usage:
                raise Conflict('unknown usage cannot be reset')
            if record.budget.stop_reason is not None and snapshot.stop_reason != record.budget.stop_reason:
                raise Conflict('a saved budget stop cannot be cleared')
            previous = record.budget.counters
            current = snapshot.counters
            if (previous.tokens_used is not None and current.tokens_used is not None
                    and current.tokens_used < previous.tokens_used):
                raise Conflict('used tokens cannot decrease')
            for field in ('tool_attempts', 'model_calls', 'replans', 'tokens_reserved', 'active_ms'):
                if getattr(current, field) < getattr(previous, field):
                    raise Conflict('durable counters cannot decrease')
            kind = None
            if current.model_calls > previous.model_calls:
                if current.model_calls != previous.model_calls + 1 or not snapshot.pending_outputs:
                    raise Conflict('invalid model reservation checkpoint')
                kind = 'MODEL'
            if current.tool_attempts > previous.tool_attempts:
                if kind or current.tool_attempts != previous.tool_attempts + 1:
                    raise Conflict('invalid tool reservation checkpoint')
                kind = 'TOOL'
            if kind:
                call = ExecutionCall(case_id=self.case_id, run_id=self.run_id,
                    call_id='call-' + uuid.uuid4().hex, fence=self.fence, kind=kind,
                    operation='model_completion' if kind == 'MODEL' else 'source_tool', status='PENDING',
                    started_at=at, deadline_at=at,
                    reserved_output=snapshot.pending_outputs[-1] if kind == 'MODEL' else 0)
                write_call(self.conn, call, insert=True)
            updated = record.model_copy(update={'budget': snapshot, 'heartbeat_at': at,
                'expires_at': max(record.expires_at, at + self.lease_seconds)})
            write_record(self.conn, updated)
            case = load_case(self.conn, self.case_id)
            _save_state(self.conn, case.model_copy(update={'counters': snapshot.counters}), case.version)
            if kind or snapshot.pending_outputs != record.budget.pending_outputs:
                event(self.conn, updated, 'RESERVED' if kind else 'CHECKPOINT', at)
            if kind:
                call_trace(self.conn, updated, call, 'CALL_RESERVED', at)

    def pending(self, kind):
        matches = [c for c in list_calls(self.conn, case_id=self.case_id, run_id=self.run_id)
                   if c.status == 'PENDING' and c.kind == kind and c.fence == self.fence]
        if len(matches) != 1:
            raise Conflict('call reservation is missing or ambiguous')
        return matches[0]

    def start_call(self, kind, operation, deadline_s, request=None):
        with transaction(self.conn):
            record = self.assert_owned()
            call = self.pending(kind)
            if call.request_hash is not None:
                raise Conflict('a bound call cannot be dispatched twice')
            at = now(self.clock)
            if type(deadline_s) not in (int, float) or not 0 < deadline_s <= record.budget.limits.max_active_seconds:
                raise ValueError('call deadline must fit the saved active-time allowance')
            request_hash = hashlib.sha256(json.dumps(request, sort_keys=True, ensure_ascii=True).encode()).hexdigest()
            write_call(self.conn, call.model_copy(update={'operation': operation,
                       'request_hash': request_hash, 'deadline_at': at + deadline_s}))
            # Long synchronous model calls have a declared timeout; the lease
            # covers that bounded I/O plus grace, without a separate polling thread.
            # Keep heartbeat tied to the last active-time snapshot. Moving it
            # during binding without a new counter would erase that interval
            # when recovery charges from heartbeat through lease expiry.
            write_record(self.conn, record.model_copy(update={
                'expires_at': max(record.expires_at, at + deadline_s + 5)}))
            call = self.pending(kind)
            fields = {'argument_policy': 'MASKED_EVIDENCE', 'prompt_version':model_context(request[0])} if kind=='MODEL' else {
                'argument_policy':'SAVED_WEATHER_LOCATION_TIME' if operation=='weather' else 'BOUND_POLICY_CHECK'}
            if operation=='policy_retrieval' and isinstance(request,list) and len(request)==3:
                fields['check_name']=request[2]
            call_trace(self.conn, record, call, 'CALL_DISPATCHED', at, **fields)
            return call.call_id

    def save_candidate(self, result, budget):
        with transaction(self.conn):
            self.persist(budget)
            record = self.assert_owned()
            result = result.model_copy(update={'counters': record.budget.counters})
            from adjudicator.storage.ledger import _validate_result
            _validate_result(self.conn, result)
            if (result.case_id, result.run_id, result.case_version) != (self.case_id, self.run_id, record.case_version):
                raise Conflict('validated result does not match the owned execution')
            write_record(self.conn, record.model_copy(update={'validated_result': result}))
            event(self.conn, record, 'CHECKPOINT', now(self.clock))
            return result

    def finalize_undispatched(self, budget):
        """Close reservations denied by a deadline before request binding/I/O.

        Attempts/reserved-output totals never decrease. A call lacking a bound
        request is provably not dispatched by this adapter, so no unknown usage
        is invented; bound interrupted calls remain for explicit recovery.
        """
        with transaction(self.conn):
            self.assert_owned()
            calls = [c for c in list_calls(self.conn, case_id=self.case_id, run_id=self.run_id)
                     if c.status == 'PENDING' and c.request_hash is None]
            if not calls:
                return
            completed=[]
            for call in calls:
                completed.append(call.model_copy(update={'status':'COMPLETED', 'response':{'dispatch':'NOT_STARTED'}, 'completed_at':now(self.clock)}))
                write_call(self.conn, call.model_copy(update={'status': 'COMPLETED',
                    'response': {'dispatch': 'NOT_STARTED'}, 'completed_at': now(self.clock)}))
                if call.kind == 'MODEL':
                    if budget._pending != (call.reserved_output,):
                        raise Conflict('unstarted model reservation does not match the saved budget')
                    budget._pending = ()
            self.persist(budget)
            current=self.assert_owned()
            for call in completed:
                call_trace(self.conn,current,call,'CALL_COMPLETED',now(self.clock))

    def close(self, status, case, counters):
        # Caller owns the state/result transaction. Do not renew after a status
        # change; fencing invalidates every callback still holding this session.
        record = load_execution(self.conn, case_id=self.case_id, run_id=self.run_id)
        if (record.owner, record.fence, record.status) != (self.owner, self.fence, 'ACTIVE'):
            raise Conflict('execution ownership changed before close')
        at = now(self.clock)
        budget = record.budget.model_copy(update={'counters': counters})
        updated = record.model_copy(update={'status': status, 'fence': record.fence + 1,
            'case_version': case.version, 'heartbeat_at': at, 'expires_at': at, 'budget': budget})
        write_record(self.conn, updated)
        event(self.conn, updated, status, at)


def create_execution(conn, started, packet, budget, *, clock=None, lease_seconds=30, inherited_calls=None):
    at = now(clock)
    state = DurableBudgetState(limits=ExecutionLimits(max_replans=budget.max_replans,
        max_tool_attempts=budget.max_tool_attempts, max_active_seconds=budget.max_active_seconds,
        max_tokens=budget.max_tokens), counters=budget.snapshot())
    record = ExecutionRecord(case_id=started.case_id, run_id=started.run_id,
        case_version=started.version, invoice_version=started.confirmed_invoice_version,
        packet_hash=packet.packet_hash, owner=uuid.uuid4().hex, fence=1, status='ACTIVE',
        heartbeat_at=at, expires_at=at + lease_seconds, budget=state,
        source_input_hash=source_input_hash(conn, started.case_id),trace_version="trace-event-v1")
    conn.execute('INSERT INTO run_execution VALUES (?,?,?,?,?)',
                 (record.case_id, record.run_id, record.fence, record.owner, record.model_dump_json()))
    if inherited_calls is not None:
        for call in inherited_calls:
            write_call(conn, call.model_copy(update={'case_id': record.case_id, 'run_id': record.run_id,
                'fence': 1, 'origin_run_id': call.origin_run_id or call.run_id}), insert=True)
    else:
        for attempt in packet.tool_attempts:
            write_call(conn, ExecutionCall(case_id=record.case_id, run_id=record.run_id,
                call_id=attempt.attempt_id, fence=1, kind='TOOL', operation='preparation', status='COMPLETED',
                started_at=at, deadline_at=at, completed_at=at, reserved_output=0,
                tool_attempt_id=attempt.attempt_id, evidence_ids=[attempt.evidence_id] if attempt.evidence_id else []), insert=True)
    # The exact same snapshot must be visible through both case and execution.
    _save_state(conn, started.model_copy(update={'counters': state.counters}), started.version)
    event(conn, record, 'ACQUIRED', at)
    for call in list_calls(conn,case_id=record.case_id,run_id=record.run_id):
        if call.origin_run_id is None:
            call_trace(conn,record,call,'PREPARATION_COMPLETED',at,argument_policy='LOCAL_PREPARATION')
    from adjudicator.storage.checks import list_checks
    for saved in list_checks(conn,case_id=record.case_id,run_id=record.run_id):
        append_trace(conn,record.case_id,record.run_id,'CHECK_SNAPSHOT',at,
            refs={'evidence_refs':saved.check.evidence_ids},check_name=saved.check.name,
            check_status=saved.check.status,counters=state.counters,fence=record.fence)
    return ExecutionSession(conn, record, clock=clock, lease_seconds=lease_seconds)


class DurableRunBudget(RunBudget):
    def __init__(self, session, state, *, clock):
        self.session = session
        super().__init__(**state.limits.model_dump(), counters=state.counters, clock=clock)
        self._pending = tuple(state.pending_outputs)
        self._unknown_usage, self.reason = state.unknown_usage, state.stop_reason

    def durable_state(self):
        return DurableBudgetState(limits=ExecutionLimits(max_replans=self.max_replans,
            max_tool_attempts=self.max_tool_attempts, max_active_seconds=self.max_active_seconds,
            max_tokens=self.max_tokens), counters=self.snapshot(), pending_outputs=list(self._pending),
            unknown_usage=self._unknown_usage, stop_reason=self.reason)

    def _publish(self):
        self.session.persist(self)

    def start_model(self, system, user, deadline_s):
        if deadline_s <= 0:
            self.check_time()
        return self.session.start_call('MODEL', 'model_completion', deadline_s, [system, user])

    def finish_model(self, reply):
        failure = None
        with transaction(self.session.conn):
            self.session.assert_owned()
            call = self.session.pending('MODEL')
            try:
                super().settle_model(reply.usage if reply is not None else None)
            except BudgetExceeded as exc:
                # Settlement and an exhaustion stop must commit together, even
                # though the exception is propagated to the workflow afterwards.
                failure = exc
            at = now(self.session.clock)
            response = None if reply is None else {
                'ok': bool(reply.ok), 'content': reply.content if isinstance(reply.content, str)
                    and len(reply.content) <= MAX_MODEL_TEXT_CHARS else None,
                'model_id': reply.model_id if isinstance(reply.model_id, str) else None,
                'error_kind': reply.error_kind, 'total_tokens': reply.usage.get('total_tokens')
                    if isinstance(reply.usage, dict) and type(reply.usage.get('total_tokens')) is int
                    and reply.usage['total_tokens'] >= 0 else None,
                'usage_known': isinstance(reply.usage, dict)
                    and type(reply.usage.get('total_tokens')) is int and reply.usage['total_tokens'] >= 0}
            write_call(self.session.conn, call.model_copy(update={'status': 'COMPLETED' if reply is not None
                else 'INTERRUPTED_UNKNOWN', 'response': response, 'completed_at': at}))
            record = load_execution(self.session.conn, case_id=self.session.case_id, run_id=self.session.run_id)
            event(self.session.conn, record, 'CALL_COMPLETED' if reply is not None else 'CALL_UNKNOWN', at)
            call_trace(self.session.conn, record, call.model_copy(update={'status':'COMPLETED' if reply is not None else 'INTERRUPTED_UNKNOWN',
                'response':response,'completed_at':at}),'CALL_COMPLETED' if reply is not None else 'CALL_UNKNOWN',at)
        if failure is not None:
            raise failure

    def start_tool(self, operation, deadline_s, request=None):
        if deadline_s <= 0:
            self.check_time()
        return self.session.start_call('TOOL', operation, deadline_s, request)

    @contextmanager
    def tool_completion(self, call_id):
        with transaction(self.session.conn):
            self.session.assert_owned()
            call = self.session.pending('TOOL')
            if call.call_id != call_id:
                raise Conflict('tool completion does not match its pending reservation')
            receipt = {}
            yield receipt
            self.checkpoint()
            at = now(self.session.clock)
            write_call(self.session.conn, call.model_copy(update={'status': 'COMPLETED', 'completed_at': at, **receipt}))
            record = load_execution(self.session.conn, case_id=self.session.case_id, run_id=self.session.run_id)
            event(self.session.conn, record, 'CALL_COMPLETED', at)
            call_trace(self.session.conn,record,call.model_copy(update={'status':'COMPLETED','completed_at':at,**receipt}),
                'CALL_COMPLETED',at)

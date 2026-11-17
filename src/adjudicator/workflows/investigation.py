"""Confirmed intake to persisted recommendation and an explicit human review gate."""
import hashlib
import math
import sqlite3
import time
from collections.abc import Callable

from adjudicator.contracts.enums import ExecutionState, ProvenanceMode, ReviewDecision, StopReason, WorkflowMode
from adjudicator.contracts.schemas import CaseState, InvestigationResult, PolicyChunk, ReviewAction, BudgetCounters, utcnow
from adjudicator.ingestion.errors import Conflict
from adjudicator.ingestion.intake import _save_state, investigation_inputs, load_case, load_declarations, load_draft
from adjudicator.llm.client import ModelClient
from adjudicator.retrieval.policy import PolicyIndex
from adjudicator.retrieval.questions import retrieve_questions
from adjudicator.security.evidence import masker_for_packet
from adjudicator.storage.checks import initialize_checks, list_checks
from adjudicator.storage.db import transaction
from adjudicator.storage.decisions import list_decisions
from adjudicator.storage.ledger import _save_result, create_run, list_evidence, load_result
from adjudicator.verification.service import validate_policy_result
from adjudicator.workflows.baseline import build_packet, partial_result, run_mode
from adjudicator.workflows.budget import BudgetExceeded, RunBudget
from adjudicator.workflows.durable import DurableRunBudget, create_execution
from adjudicator.storage.execution import assert_execution_write, current_session, execution_context, load_execution
from adjudicator.workflows.states import transition
from adjudicator.workflows.preparation import PreparedInvestigation, validate_preparation


def _owned(conn, started: CaseState) -> CaseState:
    assert_execution_write(conn, started.case_id, started.run_id)
    current = load_case(conn, started.case_id)
    if (current.version, current.run_id, current.execution_state, current.confirmed_invoice_version) != (
            started.version, started.run_id, ExecutionState.INVESTIGATING, started.confirmed_invoice_version):
        raise Conflict('investigation no longer owns this case version/run')
    return current


def _packet(claim, invoice, index, chunks, declarations=None, ingestion_security_signals=()):
    if index is not None and chunks is not None:
        raise ValueError('choose indexed policy or explicit fixture chunks, not both')
    if index is None:
        if chunks is None:
            raise ValueError('policy index or explicit fixture chunks are required')
        provenance = {'method': 'explicit supplied chunks; source not verified'}
    else:
        retrieval = retrieve_questions(index, policy_id=claim.policy_id, policy_version=claim.policy_version,
                                       sanitized_claim={'narrative': claim.narrative})
        chunks = retrieval.chunks
        provenance = {**index.provenance, 'queries': [q.query for q in retrieval.questions],
                      'chunk_ids': [c.chunk_id for c in chunks],
                      'selections': [q.model_dump(mode='json') for q in retrieval.questions]}
    if ingestion_security_signals:
        provenance = {**provenance, 'ingestion_security_signals': list(ingestion_security_signals)}
    return build_packet(claim, chunks, invoice, policy_provenance=provenance, declarations=declarations)


def _review_gate(conn, started, result):
    # No external call occurs here: result and case state commit together, after all binding checks.
    with transaction(conn):
        case = _owned(conn, started)
        if (result.case_id, result.run_id, result.case_version) != (case.case_id, case.run_id, case.version):
            raise Conflict('recommendation does not match the active case version/run')
        _save_result(conn, result)
        checks = [r.check for r in list_checks(conn, case_id=case.case_id, run_id=case.run_id)]
        evidence_ids = [e.evidence_id for e in list_evidence(conn, case_id=case.case_id, run_id=case.run_id)]
        reviewed = _save_state(conn, transition(case, ExecutionState.AWAITING_REVIEW, version=case.version + 1,
            triage_outcome=result.triage_outcome, required_checks=checks, evidence_ids=evidence_ids,
            counters=result.counters, stop_reason=result.stop_reason,
            plan=[f"{d.action}: {d.gap}" for d in list_decisions(conn, case_id=case.case_id, run_id=case.run_id)],
            updated_at=utcnow()), case.version)
        if current_session() is not None:
            current_session().close('REVIEW', reviewed, result.counters)
        from adjudicator.storage.continuations import finish_continuation
        finish_continuation(conn, started.case_id, started.run_id)


def _fail_owned(conn, started, budget=None):
    # A concurrent cancellation/amendment wins; exception cleanup must never resurrect its old run.
    with transaction(conn):
        current = load_case(conn, started.case_id)
        if (current.version, current.run_id, current.execution_state) == (
                started.version, started.run_id, ExecutionState.INVESTIGATING):
            try:
                assert_execution_write(conn, started.case_id, started.run_id)
            except Conflict:
                return  # expiry/takeover must not let exception cleanup fence a newer worker
            # Preserve durable token/call accounting if a failed settlement
            # rolled back, but include all process-observed active time before
            # releasing the lease (factory/cleanup work may lack checkpoints).
            counters = current.counters
            if budget is not None:
                counters = counters.model_copy(update={'active_ms': max(counters.active_ms, budget.snapshot().active_ms)})
            failed = _save_state(conn, transition(current, ExecutionState.FAILED, version=current.version + 1,
                                        counters=counters, triage_outcome=None, updated_at=utcnow()), current.version)
            if current_session() is not None:
                current_session().close('FAILED', failed, failed.counters)


def investigate_case(conn: sqlite3.Connection, *, case_id: str, run_id: str, expected_case_version: int,
                     client_factory: Callable[[], ModelClient], index: PolicyIndex | None = None,
                     chunks: list[PolicyChunk] | None = None, max_active_seconds: int = 120,
                     max_tokens: int = 36000, max_replans: int = 2, max_tool_attempts: int = 8, workflow_mode: WorkflowMode = WorkflowMode.ONE_PASS_BASELINE,
                     weather_mode: ProvenanceMode = ProvenanceMode.REPLAYED,
                     lease_clock=None, lease_seconds: float = 30, shared_preparation: PreparedInvestigation | None = None) -> InvestigationResult:
    """Run one explicit investigation mode; completed recommendations always wait for human review."""
    workflow_mode, weather_mode = WorkflowMode(workflow_mode), ProvenanceMode(weather_mode)
    case = load_case(conn, case_id)
    if case.version != expected_case_version:
        raise Conflict('stale case version')
    claim, invoice, invoice_version = investigation_inputs(conn, case_id)
    if max_tool_attempts < 2:
        raise ValueError('initial preparation requires allowance for two tool attempts')
    shared_packet = validate_preparation(shared_preparation,conn,case_id=case_id,index=index,chunks=chunks) if shared_preparation is not None else None
    started = None
    def checkpoint(counters):
        if started is not None:
            # Counters update the owned snapshot without changing the lifecycle version mid-run.
            with transaction(conn):
                current = _owned(conn, started)
                _save_state(conn, current.model_copy(update={'counters': counters, 'updated_at': utcnow()}), current.version)
    budget = RunBudget(max_replans=max_replans, max_tool_attempts=max_tool_attempts,
        max_active_seconds=max_active_seconds, max_tokens=max_tokens,
        counters=BudgetCounters(active_ms=shared_preparation.active_ms,tokens_used=0) if shared_preparation else None,
        on_change=checkpoint, clock=time.monotonic)
    # Shared preparation is a local two-operation batch: reserve its minimum before either operation starts.
    budget.reserve_tool()
    budget.reserve_tool()
    # Confirmation changes invoice values, not the full-document security audit.
    # Old drafts need re-extraction; absent screening must not imply clean text.
    draft = load_draft(conn, case_id, case.draft_version) if case.draft_version is not None else None
    ingestion_signals = (draft.security_signals if draft and draft.extractor_version == 'layout-v2-injection-screen'
                         else ['injection-screen-v1:UNSCREENED_PDF:root'] if draft else [])
    packet = shared_packet if shared_packet is not None else _packet(claim, invoice, index, chunks, load_declarations(conn, case_id), ingestion_signals)
    masker_for_packet(packet)  # unsupported privacy preparation must fail before client creation
    with transaction(conn):
        # Re-check the private receipt under the case transition transaction;
        # editing intake after preparation cannot dispatch a different source.
        if shared_preparation is not None:
            validate_preparation(shared_preparation,conn,case_id=case_id,index=index,chunks=chunks)
        case = load_case(conn, case_id)
        if case.version != expected_case_version or case.confirmed_invoice_version != invoice_version:
            raise Conflict('stale case version or confirmed invoice')
        if conn.execute('SELECT 1 FROM evidence_runs WHERE run_id=?', (run_id,)).fetchone():
            raise Conflict('run ID is already in use; investigation cannot replay completed calls')
        started = _save_state(conn, transition(case, ExecutionState.INVESTIGATING, version=case.version + 1,
            run_id=run_id, workflow_mode=workflow_mode, triage_outcome=None,
            stop_reason=None, counters=budget.snapshot(), updated_at=utcnow()), case.version)
        create_run(conn, packet, case_id=case_id, run_id=run_id, workflow_mode=workflow_mode)
        initialize_checks(conn, case_id=case_id, run_id=run_id)
        session = create_execution(conn, started, packet, budget, clock=lease_clock, lease_seconds=lease_seconds)
    record = load_execution(conn, case_id=case_id, run_id=run_id)
    durable = DurableRunBudget(session, record.budget, clock=time.monotonic)
    # Preserve the original preparation clock without rounding away time during
    # the handoff from the in-memory preparation batch to durable execution.
    durable._started, durable._initial_ms = budget._started, budget._initial_ms
    budget = durable
    with execution_context(session):
        try:
            result = None
            try:
                budget.check_time()
                client = client_factory()
                result = run_mode(workflow_mode, packet, client, case_id=case_id, run_id=run_id,
                    conn=conn, claim=claim, index=index, weather_mode=weather_mode, budget=budget,
                    max_replans=max_replans, max_tool_attempts=max_tool_attempts,
                    max_active_seconds=max_active_seconds, max_tokens=max_tokens)
                _owned(conn, started)
                if (result.case_id, result.run_id) != (case_id, run_id):
                    raise Conflict('recommendation does not match the active case/run')
                result = result.model_copy(update={'case_version': started.version})
                # Option A (D-038): fixed/dynamic run the citation checker on the shared budget; baseline stays one call.
                semantic = client if workflow_mode != WorkflowMode.ONE_PASS_BASELINE else None
                result, _ = validate_policy_result(conn, result, index, client=semantic, budget=budget,
                    remaining_tokens=max_tokens, deadline_s=max_active_seconds)
                budget.check_time()
            except BudgetExceeded:
                result = partial_result(packet, case_id=case_id, run_id=run_id, workflow_mode=workflow_mode,
                                        budget=budget, weather=result.weather if result is not None else None)
            session.finalize_undispatched(budget)
            result = result.model_copy(update={'case_version': started.version, 'counters': budget.snapshot()})
            result = session.save_candidate(result, budget)
            _review_gate(conn, started, result)
            return result
        except Exception:
            _fail_owned(conn, started, budget)
            raise


def cancel_case(conn: sqlite3.Connection, *, case_id: str, expected_case_version: int) -> CaseState:
    """PLAN 2J: cancellation wins. A running worker's next budget checkpoint or review gate sees a case it
    no longer owns, so it cannot dispatch another call or save a late result; recorded evidence is kept."""
    with transaction(conn):
        case = load_case(conn, case_id)
        if case.execution_state == ExecutionState.CANCELLED:
            return case  # repeat cancel is a no-op
        if case.version != expected_case_version:
            raise Conflict('stale case version')
        cancelled = _save_state(conn, transition(case, ExecutionState.CANCELLED, version=case.version + 1,
            stop_reason=StopReason.USER_CANCELLED, updated_at=utcnow()), case.version)
        if case.run_id is not None:
            from adjudicator.storage.execution import event, list_calls, now, write_call, write_record
            if conn.execute('SELECT 1 FROM run_execution WHERE case_id=? AND run_id=?',
                            (case.case_id, case.run_id)).fetchone():
                record = load_execution(conn, case_id=case.case_id, run_id=case.run_id)
                at = now()
                pending = [c for c in list_calls(conn, case_id=case.case_id, run_id=case.run_id) if c.status == 'PENDING']
                unknown = record.budget.unknown_usage or any(c.kind == 'MODEL' for c in pending)
                # Charge uncertain active work once, up to cancellation/lease
                # expiry. Closed review time is zero because expiry=heartbeat.
                # A backwards clock conservatively charges the old lease window.
                until = record.expires_at if at < record.heartbeat_at else min(at, record.expires_at)
                extra_ms = math.ceil(max(0, until - record.heartbeat_at) * 1000)
                counters = record.budget.counters.model_copy(update={'tokens_used': None if unknown
                    else record.budget.counters.tokens_used,
                    'active_ms': record.budget.counters.active_ms + extra_ms})
                state = record.budget.model_copy(update={'counters': counters, 'unknown_usage': unknown,
                                                        'stop_reason': StopReason.USER_CANCELLED})
                record = record.model_copy(update={'status': 'CANCELLED', 'fence': record.fence + 1,
                    'case_version': cancelled.version, 'heartbeat_at': at, 'expires_at': at, 'budget': state})
                write_record(conn, record)
                for call in pending:
                    write_call(conn, call.model_copy(update={'status': 'INTERRUPTED_UNKNOWN', 'completed_at': at}))
                    from adjudicator.storage.traces import call_trace
                    call_trace(conn,record,call.model_copy(update={'status':'INTERRUPTED_UNKNOWN','completed_at':at}),'CALL_UNKNOWN',at)
                cancelled = _save_state(conn, cancelled.model_copy(update={'counters': counters}), cancelled.version)
                event(conn, record, 'CANCELLED', at)
        from adjudicator.storage.continuations import cancel_continuations
        cancel_continuations(conn, case.case_id, case.run_id)
        return cancelled


def review_case(conn: sqlite3.Connection, action: ReviewAction) -> CaseState:
    """Apply a local human action; never make tool/model calls or rewrite the saved recommendation."""
    action = ReviewAction.model_validate(action.model_dump())
    if action.decision != ReviewDecision.OVERRIDE_OUTCOME and action.final_outcome is not None:
        raise ValueError('only an override may supply a final outcome')
    if action.decision == ReviewDecision.REQUEST_MORE_EVIDENCE and not action.followup_question.strip():
        raise ValueError('a nonblank follow-up question is required')
    from adjudicator.storage.continuations import queue_continuation, review_hash
    fingerprint = review_hash(action)
    with transaction(conn):
        prior = conn.execute('SELECT request_hash,response_json FROM actions WHERE case_id=? AND action_id=?',
                             (action.case_id, action.action_id)).fetchone()
        if prior:
            if prior[0] != fingerprint:
                raise Conflict('action_id was already used with a different request')
            return CaseState.model_validate_json(prior[1])
        case = load_case(conn, action.case_id)
        if (case.version, case.run_id, case.execution_state) != (
                action.expected_case_version, action.run_id, ExecutionState.AWAITING_REVIEW):
            raise Conflict('review requires the current awaiting-review case version/run')
        result = load_result(conn, case_id=case.case_id, run_id=case.run_id)
        if result.case_version != case.version - 1 or result.triage_outcome != case.triage_outcome:
            raise Conflict('saved recommendation does not match the case review gate')
        followup = action.decision == ReviewDecision.REQUEST_MORE_EVIDENCE
        outcome = action.final_outcome if action.decision == ReviewDecision.OVERRIDE_OUTCOME else result.triage_outcome
        if followup:
            queue_continuation(conn, case, action)
        # Approval saves a durable queue; the resume service claims a child run
        # after restart without doing external I/O in the review transaction.
        new = _save_state(conn, transition(case,
            ExecutionState.INVESTIGATING if followup else ExecutionState.COMPLETED,
            version=case.version + 1, triage_outcome=None if followup else outcome,
            stop_reason=None if followup else case.stop_reason,
            review_history=[*case.review_history, action], updated_at=utcnow()), case.version)
        from adjudicator.storage.traces import append_trace
        append_trace(conn,case.case_id,case.run_id,'HUMAN_REVIEW',time.time(),
            refs={'action_ref':action.action_id},review_decision=action.decision,
            state_from=case.execution_state,state_to=new.execution_state,case_version=new.version,counters=new.counters)
        conn.execute('INSERT INTO actions VALUES (?,?,?,?)',
                     (action.case_id, action.action_id, fingerprint, new.model_dump_json()))
        return new

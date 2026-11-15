"""Confirmed intake to persisted recommendation and an explicit human review gate."""
import hashlib
import sqlite3
import time
from collections.abc import Callable

from adjudicator.contracts.enums import ExecutionState, ProvenanceMode, ReviewDecision, StopReason, WorkflowMode
from adjudicator.contracts.schemas import CaseState, InvestigationResult, PolicyChunk, ReviewAction, utcnow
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
from adjudicator.workflows.states import transition


def _owned(conn, started: CaseState) -> CaseState:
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
        _save_state(conn, transition(case, ExecutionState.AWAITING_REVIEW, version=case.version + 1,
            triage_outcome=result.triage_outcome, required_checks=checks, evidence_ids=evidence_ids,
            counters=result.counters, stop_reason=result.stop_reason,
            plan=[f"{d.action}: {d.gap}" for d in list_decisions(conn, case_id=case.case_id, run_id=case.run_id)],
            updated_at=utcnow()), case.version)


def _fail_owned(conn, started):
    # A concurrent cancellation/amendment wins; exception cleanup must never resurrect its old run.
    with transaction(conn):
        current = load_case(conn, started.case_id)
        if (current.version, current.run_id, current.execution_state) == (
                started.version, started.run_id, ExecutionState.INVESTIGATING):
            _save_state(conn, transition(current, ExecutionState.FAILED, version=current.version + 1,
                                        triage_outcome=None, updated_at=utcnow()), current.version)


def investigate_case(conn: sqlite3.Connection, *, case_id: str, run_id: str, expected_case_version: int,
                     client_factory: Callable[[], ModelClient], index: PolicyIndex | None = None,
                     chunks: list[PolicyChunk] | None = None, max_active_seconds: int = 120,
                     max_tokens: int = 36000, max_replans: int = 2, max_tool_attempts: int = 8, workflow_mode: WorkflowMode = WorkflowMode.ONE_PASS_BASELINE,
                     weather_mode: ProvenanceMode = ProvenanceMode.REPLAYED) -> InvestigationResult:
    """Run one explicit investigation mode; completed recommendations always wait for human review."""
    workflow_mode, weather_mode = WorkflowMode(workflow_mode), ProvenanceMode(weather_mode)
    case = load_case(conn, case_id)
    if case.version != expected_case_version:
        raise Conflict('stale case version')
    claim, invoice, invoice_version = investigation_inputs(conn, case_id)
    if max_tool_attempts < 2:
        raise ValueError('initial preparation requires allowance for two tool attempts')
    started = None
    def checkpoint(counters):
        if started is not None:
            # Counters update the owned snapshot without changing the lifecycle version mid-run.
            with transaction(conn):
                current = _owned(conn, started)
                _save_state(conn, current.model_copy(update={'counters': counters, 'updated_at': utcnow()}), current.version)
    budget = RunBudget(max_replans=max_replans, max_tool_attempts=max_tool_attempts,
        max_active_seconds=max_active_seconds, max_tokens=max_tokens, on_change=checkpoint, clock=time.monotonic)
    # Shared preparation is a local two-operation batch: reserve its minimum before either operation starts.
    budget.reserve_tool()
    budget.reserve_tool()
    # Confirmation changes invoice values, not the full-document security audit.
    # Old drafts need re-extraction; absent screening must not imply clean text.
    draft = load_draft(conn, case_id, case.draft_version) if case.draft_version is not None else None
    ingestion_signals = (draft.security_signals if draft and draft.extractor_version == 'layout-v2-injection-screen'
                         else ['injection-screen-v1:UNSCREENED_PDF:root'] if draft else [])
    packet = _packet(claim, invoice, index, chunks, load_declarations(conn, case_id), ingestion_signals)
    masker_for_packet(packet)  # unsupported privacy preparation must fail before client creation
    with transaction(conn):
        case = load_case(conn, case_id)
        if case.version != expected_case_version or case.confirmed_invoice_version != invoice_version:
            raise Conflict('stale case version or confirmed invoice')
        if conn.execute('SELECT 1 FROM evidence_runs WHERE run_id=?', (run_id,)).fetchone():
            raise Conflict('run ID is already in use; investigation cannot replay completed calls')
        started = _save_state(conn, transition(case, ExecutionState.INVESTIGATING, version=case.version + 1,
            run_id=run_id, workflow_mode=workflow_mode, triage_outcome=None,
            stop_reason=None, counters=budget.snapshot(), updated_at=utcnow()), case.version)
    try:
        create_run(conn, packet, case_id=case_id, run_id=run_id, workflow_mode=workflow_mode)
        initialize_checks(conn, case_id=case_id, run_id=run_id)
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
        result = result.model_copy(update={'case_version': started.version, 'counters': budget.snapshot()})
        _review_gate(conn, started, result)
        return result
    except Exception:
        _fail_owned(conn, started)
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
        return _save_state(conn, transition(case, ExecutionState.CANCELLED, version=case.version + 1,
            stop_reason=StopReason.USER_CANCELLED, updated_at=utcnow()), case.version)


def review_case(conn: sqlite3.Connection, action: ReviewAction) -> CaseState:
    """Apply a local human action; never make tool/model calls or rewrite the saved recommendation."""
    action = ReviewAction.model_validate(action.model_dump())
    if action.decision != ReviewDecision.OVERRIDE_OUTCOME and action.final_outcome is not None:
        raise ValueError('only an override may supply a final outcome')
    if action.decision == ReviewDecision.REQUEST_MORE_EVIDENCE and not action.followup_question.strip():
        raise ValueError('a nonblank follow-up question is required')
    fingerprint = hashlib.sha256(action.model_dump_json().encode()).hexdigest()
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
        # shortcut: human-review resumption awaits budget/recovery integration; never redispatch the immutable old run here.
        new = _save_state(conn, transition(case,
            ExecutionState.INVESTIGATING if followup else ExecutionState.COMPLETED,
            version=case.version + 1, triage_outcome=None if followup else outcome,
            stop_reason=None if followup else case.stop_reason,
            review_history=[*case.review_history, action], updated_at=utcnow()), case.version)
        conn.execute('INSERT INTO actions VALUES (?,?,?,?)',
                     (action.case_id, action.action_id, fingerprint, new.model_dump_json()))
        return new

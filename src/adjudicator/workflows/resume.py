"""One human-approved child execution using saved evidence and cumulative limits."""
import hashlib
import json
import time

from adjudicator.contracts.enums import CheckStatus, ExecutionState, ProvenanceMode, StopReason, WorkflowMode
from adjudicator.contracts.schemas import ClaimInput, EvidenceEntry, Finding, InvoicePayload, InvestigationResult, ResumeRequest, utcnow
from adjudicator.ingestion.errors import Conflict
from adjudicator.ingestion.intake import _save_state, load_case
from adjudicator.security.evidence import masker_for_packet
from adjudicator.security.injection import packet_signals, screen
from adjudicator.storage.checks import initialize_checks, list_checks, record_check
from adjudicator.storage.assessments import list_assessments, save_assessment
from adjudicator.storage.continuations import (
    ensure_queue, load_continuation, review_hash, save_continuation, selected_checks, validate_allowance,
)
from adjudicator.storage.db import transaction
from adjudicator.storage.execution import execution_context, list_calls, load_execution
from adjudicator.storage.ledger import append_evidence, create_run, list_evidence, load_packet, load_result
from adjudicator.verification.service import validate_policy_result, _m1_finding
from adjudicator.workflows.baseline import is_material, partial_result, run_recommendation, security_review_result
from adjudicator.workflows.budget import BudgetExceeded, RunBudget
from adjudicator.workflows.durable import DurableRunBudget, create_execution
from adjudicator.workflows.engine import _policy_followup, _weather
from adjudicator.workflows.investigation import _fail_owned, _review_gate


def _fingerprint(request):
    return hashlib.sha256(request.model_dump_json().encode()).hexdigest()


def _source_plan(checks, selected):
    if selected == ['ARITHMETIC']:
        return []  # Explicit saved-calculation explanation; no external source dispatch.
    by_name = {item.check.name: item for item in checks}
    sources = []
    for name in selected:
        record = by_name[name]
        if record.check.status == 'SATISFIED':
            raise Conflict('approved check is already completed; do not silently repeat it')
        if name == 'WEATHER':
            sources.append(name)
        elif name.startswith('POLICY_') and (not record.questions or any(q.gap or not q.excerpts for q in record.questions)):
            sources.append(name)
    return sources


def _index_binding(packet, index, sources):
    if index is None:
        if any(name.startswith('POLICY_') for name in sources):
            raise Conflict('approved policy retrieval needs the bound policy index')
        return
    if (index.policy_id, index.policy_version) != (packet.policy_id, packet.policy_version):
        raise Conflict('continuation policy/version does not match its parent')
    for attempt in packet.tool_attempts:
        value = attempt.provenance.get('source_sha256') if attempt.tool_name == 'policy_retrieval' else None
        if value is not None and value != index.provenance.get('source_sha256'):
            raise Conflict('continuation index differs from the sealed policy source')


def _clone_context(conn, case_id, parent, child, packet, records, mode, *, invoice_only=False):
    # Copy immutable source facts into the child namespace, never mutate parent
    # results or masquerade copied receipts as fresh calls. Semantic proofs stay
    # with their original facts/context; the child must assess its current context.
    create_run(conn, packet, case_id=case_id, run_id=child, workflow_mode=mode)
    initial = {e.evidence_id for e in packet.evidence}
    for entry in list_evidence(conn, case_id=case_id, run_id=parent.run_id):
        if entry.evidence_id not in initial:
            append_evidence(conn, entry.model_copy(update={'run_id': child}))
    if invoice_only:
        # No new claim facts are admitted in this branch. Carry the original
        # immutable proofs with their original timestamps, usage and source hashes,
        # labelled inherited; never bypass the check registry's proof validation.
        for audit in list_assessments(conn, case_id=case_id, run_id=parent.run_id):
            save_assessment(conn, audit.model_copy(update={'run_id': child,
                'limitations': [*audit.limitations, f'Inherited from {parent.run_id}; no new semantic verification in invoice-only clarification.']}))
    initialize_checks(conn, case_id=case_id, run_id=child)
    for record in records:
        check = record.check.model_copy(update={'superseded_attempt_ids': []})
        if invoice_only and check.name != 'ARITHMETIC':
            check = check.model_copy(update={'note': f'Inherited from {parent.run_id}; not rechecked during invoice-only clarification. ' + (check.note or '')})
        elif check.name in ('POLICY_COVERAGE', 'POLICY_EXCLUSIONS'):
            check = check.model_copy(update={'status': CheckStatus.UNRESOLVED,
                'note': 'Human continuation requires support assessment in the current evidence context.'})
        record_check(conn, check, case_id=case_id, run_id=child, expected_revision=1,
            attempt_id='carry-' + check.name.lower().replace('_', '-'), questions=record.questions)


def preflight_resume(conn, request: ResumeRequest, *, index=None):
    """Validate the saved approval without claiming work or making external calls.

    HTTP acceptance and the worker both call this under a transaction. The worker
    rechecks all facts when claiming; a queued job grants no additional authority.
    A completed receipt returns its immutable result without dispatching again.
    """
    fingerprint = _fingerprint(request)
    prior = conn.execute('SELECT request_hash,response_json FROM actions WHERE case_id=? AND action_id=?',
                         (request.case_id, request.action_id)).fetchone()
    if prior:
        if prior[0] != fingerprint:
            raise Conflict('resume action ID was already used with different content')
        queued = load_continuation(conn, case_id=request.case_id, review_action_id=request.review_action_id)
        try:
            receipt = json.loads(prior[1])
            if not isinstance(receipt, dict) or set(receipt) != {'operation', 'run_id'}:
                raise ValueError('receipt shape')
        except (ValueError, TypeError):
            raise Conflict('saved resume receipt is incompatible or corrupt') from None
        if (receipt.get('operation'), receipt.get('run_id'), queued.resume_hash, queued.resume_action_id) != (
                'RESUME', queued.child_run_id, fingerprint, request.action_id):
            raise Conflict('resume receipt does not match its approved continuation')
        if queued.status == 'CANCELLED':
            raise Conflict('the continuation was cancelled and cannot be resumed')
        if queued.status == 'DONE':
            return load_result(conn, case_id=request.case_id, run_id=queued.child_run_id)
        raise Conflict('resume is already claimed; inspect/recover the child execution rather than dispatch again')
    case = load_case(conn, request.case_id)
    if (case.execution_state, case.version, case.run_id) != (
            ExecutionState.INVESTIGATING, request.expected_case_version, request.parent_run_id):
        raise Conflict('resume requires the current saved human-requested continuation')
    queued = ensure_queue(conn, case, request.review_action_id)
    if queued.status != 'QUEUED' or queued.approved_case_version != case.version:
        raise Conflict('this human request was already claimed or superseded')
    if not case.review_history:
        raise Conflict('resume requires saved human approval')
    action = case.review_history[-1]
    approved_action = conn.execute('SELECT request_hash FROM actions WHERE case_id=? AND action_id=?',
                                   (case.case_id, action.action_id)).fetchone()
    if (action.action_id != queued.review_action_id or action.run_id != request.parent_run_id
            or action.decision != 'REQUEST_MORE_EVIDENCE' or review_hash(action) != queued.review_hash
            or approved_action is None or approved_action[0] != queued.review_hash
            or selected_checks(conn, action) != queued.selected_checks):
        raise Conflict('saved continuation does not match its human approval')
    parent = validate_allowance(conn, case.case_id, request.parent_run_id)
    if load_result(conn, case_id=case.case_id, run_id=request.parent_run_id).workflow_mode != case.workflow_mode:
        raise Conflict('saved case and original workflow mode disagree')
    if (parent.budget != queued.approved_budget or parent.packet_hash != queued.packet_hash
            or parent.invoice_version != case.confirmed_invoice_version
            or parent.invoice_version != queued.invoice_version or case.counters != parent.budget.counters):
        raise Conflict('saved limits, invoice or packet changed after approval')
    packet = load_packet(conn, case_id=case.case_id, run_id=request.parent_run_id)
    masker_for_packet(packet)
    records = list_checks(conn, case_id=case.case_id, run_id=request.parent_run_id)
    if 'ARITHMETIC' in queued.selected_checks and (queued.selected_checks != ['ARITHMETIC']
            or packet.arithmetic.status != 'MISMATCH'):
        raise Conflict('invoice clarification requires a saved mismatch and an invoice-only plan')
    if queued.selected_checks == ['ARITHMETIC'] and request.additional_context is not None:
        raise Conflict('invoice-only explanation accepts no new facts; approve context reassessment for new evidence')
    sources = _source_plan(records, queued.selected_checks)
    if not sources and not queued.selected_checks and request.additional_context is None:
        raise Conflict('provide supplemental context or approve an unresolved check; completed work will not be repeated')
    if screen([action.followup_question, request.additional_context]):
        raise Conflict('supplemental text requires manual security handling')
    if packet_signals(packet, list_evidence(conn, case_id=case.case_id, run_id=request.parent_run_id)):
        raise Conflict('parent evidence requires security handling before continuation')
    _index_binding(packet, index, sources)
    claim = ClaimInput.model_validate_json(conn.execute('SELECT claim_json FROM cases WHERE case_id=?',
                                                       (case.case_id,)).fetchone()[0])
    row = conn.execute('SELECT invoice_json FROM confirmed_invoices WHERE case_id=? AND invoice_version=?',
                        (case.case_id, case.confirmed_invoice_version)).fetchone()
    if (row is None or InvoicePayload.model_validate_json(row[0]).model_dump(mode='json') != packet.claim_view['invoice']
            or claim.case_id != packet.source_case_id
            or (claim.policy_id, claim.policy_version) != (packet.policy_id, packet.policy_version)):
        raise Conflict('authoritative confirmed input no longer matches this evidence packet')
    if len(sources) > parent.budget.limits.max_tool_attempts - parent.budget.counters.tool_attempts:
        raise Conflict('remaining tool allowance cannot cover the approved plan')
    return case, queued, parent, packet, records, sources, claim, action


def resume_case(conn, request: ResumeRequest, *, client_factory, index=None,
                weather_mode=ProvenanceMode.REPLAYED, lease_clock=None, lease_seconds=30):
    """Claim once, perform the saved bounded plan, and save another review gate.

    Retries after a completed response return the stored result; a claimed but
    interrupted execution requires recover_case rather than blind redispatch.
    No caller-provided budget/coordinates/path/URL/tool arguments are accepted.
    """
    request = ResumeRequest.model_validate(request.model_dump())
    fingerprint = _fingerprint(request)
    weather_mode = ProvenanceMode(weather_mode)
    with transaction(conn):
        plan = preflight_resume(conn, request, index=index)
        from adjudicator.contracts.schemas import InvestigationResult
        if isinstance(plan, InvestigationResult):
            return plan
        case, queued, parent, packet, records, sources, claim, action = plan
        # Human waiting is excluded. Local child setup is charged by this new
        # monotonic segment, based on all previously saved active/call counters.
        preparation = RunBudget(**parent.budget.limits.model_dump(), counters=parent.budget.counters, clock=time.monotonic)
        preparation.reserve_replan()
        # Queued and claimed work share INVESTIGATING; this is an atomic
        # ownership/run switch, not permission for a general lifecycle self-loop.
        started = _save_state(conn, case.model_copy(update={'version': case.version + 1,
            'run_id': queued.child_run_id, 'counters': preparation.snapshot(), 'updated_at': utcnow()}), case.version)
        invoice_only = queued.selected_checks == ['ARITHMETIC']
        _clone_context(conn, case.case_id, parent, queued.child_run_id, packet, records, case.workflow_mode,
                       invoice_only=invoice_only)
        prior_result = load_result(conn, case_id=case.case_id, run_id=parent.run_id)
        append_evidence(conn, EvidenceEntry(case_id=case.case_id, run_id=queued.child_run_id,
            evidence_id='ev_prior_' + hashlib.sha256(parent.run_id.encode()).hexdigest()[:24],
            kind='PRIOR_REVIEW_FINDINGS', source_ref='parent-run-review',
            query_or_check='saved findings for human-authorized continuation', status='OK',
            provenance_mode='LIVE', created_at=utcnow(), payload={
                'status': 'HISTORICAL_RECOMMENDATION_NOT_CURRENT_FACT_OR_PROOF',
                'parent_run_id': parent.run_id, 'findings': [f.model_dump(mode='json') for f in prior_result.findings],
                'unresolved_issues': prior_result.unresolved_issues},
            limitations=['Historical recommendations are not new facts or current semantic proof; original result remains immutable.']))
        note = EvidenceEntry(case_id=case.case_id, run_id=queued.child_run_id,
            evidence_id='ev_human_' + hashlib.sha256(request.action_id.encode()).hexdigest()[:24],
            kind='HUMAN_CLARIFICATION', source_ref='human-review', query_or_check='human-requested supplemental context',
            status='OK', provenance_mode='LIVE', created_at=utcnow(), payload={
                'question': action.followup_question, 'text': request.additional_context,
                'status': 'UNVERIFIED_HUMAN_STATEMENT' if request.additional_context else 'AWAITING_EXTERNAL_EVIDENCE'},
            limitations=['Human context is untrusted evidence, not policy, invoice, location or approval instructions.'])
        append_evidence(conn, note)
        queued = queued.model_copy(update={'status': 'RUNNING', 'resume_action_id': request.action_id, 'resume_hash': fingerprint})
        save_continuation(conn, queued)
        started = _save_state(conn, started.model_copy(update={
            'required_checks': [r.check for r in list_checks(conn, case_id=case.case_id, run_id=queued.child_run_id)],
            'evidence_ids': [e.evidence_id for e in list_evidence(conn, case_id=case.case_id, run_id=queued.child_run_id)],
            'plan': ['Human-authorized bounded continuation: ' + ', '.join(queued.selected_checks)]}), started.version)
        calls = list_calls(conn, case_id=case.case_id, run_id=parent.run_id)
        session = create_execution(conn, started, packet, preparation, clock=lease_clock,
                                   lease_seconds=lease_seconds, inherited_calls=calls)
        conn.execute('INSERT INTO actions VALUES (?,?,?,?)', (case.case_id, request.action_id, fingerprint,
                     json.dumps({'operation': 'RESUME', 'run_id': queued.child_run_id})))
    scope = {'case_id': case.case_id, 'run_id': queued.child_run_id}
    stored = load_execution(conn, **scope)
    budget = DurableRunBudget(session, stored.budget, clock=time.monotonic)
    budget._started, budget._initial_ms = preparation._started, preparation._initial_ms
    with execution_context(session):
        try:
            result = None
            try:
                budget.check_time()
                safe_sources = [] if packet_signals(packet, list_evidence(conn, **scope)) else sources
                for name in safe_sources:
                    # Tools are selected only from the approved enum plan, with
                    # saved structured coordinates/policy scope and fixed adapters.
                    if name == 'WEATHER':
                        _weather(conn, claim, weather_mode, scope, budget)
                    else:
                        _policy_followup(conn, packet, index, name, scope, budget)
                    budget.check_time()
                    if packet_signals(packet, list_evidence(conn, **scope)):
                        break
                entries = list_evidence(conn, **scope)
                signals = packet_signals(packet, entries)
                if signals:
                    result = security_review_result(packet, **scope, workflow_mode=case.workflow_mode,
                                                    budget=budget, signals=signals)
                elif invoice_only:
                    # Question/context cannot grant new tools or change invoice facts.
                    # Explain saved results only; inherited policy statuses are explicitly
                    # historical, and no fresh policy assertion or proof is manufactured.
                    differences = '; '.join(f'{c.check_id}: stated {c.stated} USD, calculated {c.expected} USD, '
                        f'difference {c.difference} USD' for c in packet.arithmetic.checks if not c.within_tolerance)
                    result = InvestigationResult(case_id=case.case_id, run_id=queued.child_run_id,
                        case_version=started.version, workflow_mode=case.workflow_mode, packet_hash=packet.packet_hash,
                        triage_outcome=prior_result.triage_outcome, arithmetic=packet.arithmetic,
                        findings=[f for f in prior_result.findings if f.finding_id != 'invoice-clarification'],
                        unresolved_issues=list(prior_result.unresolved_issues), stop_reason=StopReason.CHECKS_COMPLETED,
                        counters=budget.snapshot(), prompt_version='invoice-clarification-v1',
                        validation_errors=['Invoice-only clarification uses saved arithmetic, not a new model answer. '
                            'Policy checks are inherited from the parent, not reassessed. Additional context does not amend the invoice.'])
                    if is_material(packet.arithmetic) and not any(f.finding_id == 'rule-m1' for f in result.findings):
                        result.findings.append(_m1_finding(packet))
                    result.findings.append(Finding(finding_id='invoice-clarification', category='ARITHMETIC',
                        evidence_ids=['ev_arith'], summary=(differences + '. The saved bill does not explain why these amounts differ. '
                            'Obtain an itemized explanation or corrected invoice; supplied context is unverified and does not change the authoritative amounts.')))
                else:
                    client = client_factory()
                    result = run_recommendation(packet, client, **scope, workflow_mode=case.workflow_mode,
                        evidence=entries, questions=[q for r in list_checks(conn, **scope) for q in r.questions],
                        budget=budget, max_tokens=budget.max_tokens,
                        max_active_seconds=budget.max_active_seconds, human_continuation=True)
                    result = result.model_copy(update={'case_version': started.version})
                    result, _ = validate_policy_result(conn, result, index,
                        client=client if case.workflow_mode != WorkflowMode.ONE_PASS_BASELINE else None,
                        remaining_tokens=max(0, budget.max_tokens - (budget.snapshot().tokens_used or 0)),
                        deadline_s=budget.remaining_seconds(), budget=budget)
                    budget.check_time()
            except BudgetExceeded:
                result = partial_result(packet, **scope, workflow_mode=case.workflow_mode, budget=budget)
            from adjudicator.storage.checks import get_check
            wx_ids = get_check(conn, name='WEATHER', **scope).check.evidence_ids
            weather = next(({'data': e.payload.get('data'), 'status': e.status.value,
                'error': e.payload.get('error'), 'provenance_mode': e.provenance_mode.value,
                'limitations': e.limitations} for e in list_evidence(conn, **scope)
                if e.kind == 'WEATHER_CONTEXT' and e.evidence_id in wx_ids), None)
            result = result.model_copy(update={'weather': weather})
            session.finalize_undispatched(budget)
            result = result.model_copy(update={'case_version': started.version, 'counters': budget.snapshot(),
                'validation_errors': [*result.validation_errors,
                    'Human-authorized continuation; counters include inherited calls. Initial benchmark results remain separate.']})
            result = session.save_candidate(result, budget)
            _review_gate(conn, started, result)
            return result
        except Exception:
            _fail_owned(conn, started, budget)
            raise

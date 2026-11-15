"""Shared three-mode engine with finite, trusted evidence-dependent follow-ups."""
import hashlib
import sqlite3

from adjudicator.contracts.enums import ProvenanceMode, ToolStatus, WorkflowMode
from adjudicator.contracts.schemas import (
    BudgetCounters, ClaimInput, EvidenceEntry, EvidencePacket, InvestigationResult, PolicyQuestionResult, RequiredCheck, WorkflowDecision, utcnow,
)
from adjudicator.llm.client import ModelClient
from adjudicator.retrieval.policy import MAX_CHUNK_CHARS, PolicyIndex
from adjudicator.retrieval.questions import MAX_TOTAL_CHARS, MAX_TOTAL_CHUNKS, retrieve_questions
from adjudicator.security.evidence import masker_for_packet
from adjudicator.security.injection import packet_signals
from adjudicator.storage.checks import get_check, list_checks, record_check
from adjudicator.storage.decisions import append_decision
from adjudicator.storage.ledger import LedgerConflict, append_evidence, list_evidence, load_packet, record_tool_result
from adjudicator.tools.weather import fetch_wind
from adjudicator.workflows.baseline import decide_outcome, is_material, run_baseline, run_recommendation, security_review_result, verify_seal
from adjudicator.workflows.budget import BudgetExceeded, RunBudget


# Post-preparation tools are mode-specific. Source/model text never enters a
# generic dispatcher, destination selector or tool-argument parser.
MODE_TOOL_ALLOWLIST = {
    WorkflowMode.ONE_PASS_BASELINE: frozenset(),
    WorkflowMode.FIXED_SEQUENCE_CONTROL: frozenset({'weather'}),
    WorkflowMode.DYNAMIC_ADAPTIVE_WORKFLOW: frozenset({'weather', 'policy_retrieval'}),
}


def authorize_tool(mode: WorkflowMode, tool_name: str) -> None:
    if tool_name not in MODE_TOOL_ALLOWLIST[WorkflowMode(mode)]:
        raise ValueError('source tool is not permitted in this workflow mode')


def _context(conn, packet, claim, mode, scope):
    if conn is None or claim is None:
        raise ValueError('nonbaseline modes require a stored run and validated claim')
    claim = ClaimInput.model_validate(claim.model_dump())
    verify_seal(packet)
    masker_for_packet(packet)
    stored = load_packet(conn, **scope)
    row = conn.execute('SELECT workflow_mode,result_json FROM evidence_runs WHERE case_id=? AND run_id=?',
                       (scope['case_id'], scope['run_id'])).fetchone()
    if stored.model_dump_json() != packet.model_dump_json() or row[0] != mode.value:
        raise ValueError('engine packet or workflow mode does not match its stored run')
    expected = {e.evidence_id: e.model_copy(update=scope).model_dump(mode='json') for e in packet.evidence}
    actual = {e.evidence_id: e.model_dump(mode='json') for e in list_evidence(conn, **scope)}
    if expected != actual:
        raise LedgerConflict('engine requires untouched initial evidence; partial runs need explicit recovery')
    if row[1] is not None or get_check(conn, name='WEATHER', **scope).revision != 1:
        raise LedgerConflict('this engine run was already executed; completed calls cannot be replayed')
    if (claim.case_id, claim.policy_id, claim.policy_version) != (
            packet.source_case_id, packet.policy_id, packet.policy_version):
        raise ValueError('weather claim does not match the prepared source case/policy')
    policy = [e for e in packet.evidence if e.kind == 'POLICY_EXCERPT']
    if len(policy) > MAX_TOTAL_CHUNKS or sum(len(e.payload['text']) for e in policy) > MAX_TOTAL_CHARS:
        raise ValueError('prepared policy context exceeds the engine evidence allowance')
    return claim


def _weather(conn, claim, mode, scope, budget):
    # Tool arguments come only from validated structured fields, never source instructions or model output.
    for attempt in (1, 2):
        budget.reserve_tool()
        timeout = min(5.0, budget.remaining_seconds())
        if timeout <= 0:
            budget.check_time()
        call_id = budget.start_tool('weather', timeout, [claim.location.latitude, claim.location.longitude,
            claim.incident_time.isoformat(), claim.incident_timezone, mode.value])
        tool = fetch_wind(claim.location.latitude, claim.location.longitude, claim.incident_time,
                          claim.incident_timezone, mode=mode, timeout_s=timeout)
        with budget.tool_completion(call_id) as receipt:
            budget.checkpoint()  # a cancelled run must not record a late response
            entry = record_tool_result(conn, tool, query_or_check='core incident wind context', **scope)
            usable = tool.status == ToolStatus.OK and bool(tool.data)
            status = 'SATISFIED' if usable else ('UNRESOLVED' if tool.status == ToolStatus.NO_DATA else 'FAILED')
            current = get_check(conn, name='WEATHER', **scope)
            # A later successful attempt supersedes this revision without deleting the failed evidence.
            record_check(conn, RequiredCheck(name='WEATHER', status=status, evidence_ids=[entry.evidence_id],
                note='Regional wind context available; it does not establish property-level damage.' if usable else
                     'Weather context is unavailable; no inference of fraud or absence of damage is justified.'),
                attempt_id=tool.attempt_id, expected_revision=current.revision, **scope)
            if receipt is not None:
                receipt.update(tool_attempt_id=tool.attempt_id, evidence_ids=[entry.evidence_id])
        # FR12: at most one retry, only for transient failures and only if the shared budget still allows it.
        if attempt == 2 or tool.status not in (ToolStatus.TIMEOUT, ToolStatus.ERROR) or not budget.can_reserve_tool():
            break
    return tool, entry, usable


def _decision(conn, scope, action, gap, check_name=None, evidence_ids=()):
    # These short summaries expose the evidence gap and chosen allowlisted action, not hidden reasoning.
    key = f'{action}:{check_name or "none"}'
    decision = WorkflowDecision(**scope, decision_id='decision-' + hashlib.sha256(key.encode()).hexdigest()[:20],
        action=action, gap=gap, check_name=check_name, evidence_ids=list(evidence_ids), selected_at=utcnow())
    append_decision(conn, decision)


def _policy_followup(conn, packet, index, name, scope, budget):
    budget.reserve_tool()
    call_id = budget.start_tool('policy_retrieval', budget.remaining_seconds(),
        [packet.policy_id, packet.policy_version, name])
    with budget.tool_completion(call_id) as receipt:
        retrieval = retrieve_questions(index, policy_id=packet.policy_id, policy_version=packet.policy_version,
            sanitized_claim={'narrative': packet.claim_view.get('narrative', '')}, check_names=(name,))
        entries = list_evidence(conn, **scope)
        by_chunk = {e.payload['chunk_id']: e for e in entries if e.kind == 'POLICY_EXCERPT'}
        total = sum(len(e.payload['text']) for e in by_chunk.values())
        accepted = {}
        for chunk in retrieval.chunks:
            if chunk.chunk_id in by_chunk:
                entry = by_chunk[chunk.chunk_id]
                if any(entry.payload.get(k) != v for k,v in dict(chunk_id=chunk.chunk_id, page_number=chunk.page_number,
                                                               section=chunk.section, text=chunk.text).items()):
                    raise ValueError('follow-up chunk conflicts with saved source evidence')
            else:
                if (len(by_chunk) >= MAX_TOTAL_CHUNKS or total + len(chunk.text) > MAX_TOTAL_CHARS
                        or len(chunk.text) > MAX_CHUNK_CHARS):
                    continue
                eid = 'ev_followpol_' + hashlib.sha256(chunk.chunk_id.encode()).hexdigest()[:20]
                entry = EvidenceEntry(**scope, evidence_id=eid, kind='POLICY_EXCERPT', status='OK',
                    provenance_mode='LIVE', source_ref=f'{chunk.policy_id}@{chunk.policy_version}#p{chunk.page_number}',
                    query_or_check=f'targeted {name}', created_at=utcnow(), payload={
                        'chunk_id':chunk.chunk_id, 'page_number':chunk.page_number, 'section':chunk.section,
                        'text':chunk.text, 'provenance':{k:v for k,v in index.provenance.items() if k not in {'masking','selections'}}},
                    limitations=['Retrieved context does not establish semantic support.'])
                append_evidence(conn, entry)
                by_chunk[chunk.chunk_id] = entry
                total += len(chunk.text)
            accepted[chunk.chunk_id] = chunk
        questions = []
        for q in retrieval.questions:
            excerpts = [c for c in q.excerpts if c.chunk_id in accepted]
            omitted = len(excerpts) != len(q.excerpts)
            questions.append(PolicyQuestionResult(check_name=q.check_name, query=q.query,
                chunk_ids=[c.chunk_id for c in excerpts], excerpts=excerpts,
                gap='Cumulative excerpt allowance omitted context; question remains unresolved' if omitted else q.gap))
        current = get_check(conn, name=name, **scope)
        ids = list(dict.fromkeys(by_chunk[c.chunk_id].evidence_id for q in questions for c in q.excerpts))
        gaps = [q.gap for q in questions if q.gap]
        record_check(conn, RequiredCheck(name=name, status='UNRESOLVED', evidence_ids=ids,
            note='; '.join(gaps) or 'Targeted policy context retrieved; semantic support verification remains pending.'),
            questions=questions, attempt_id='att-followup-' + name.lower(), expected_revision=current.revision, **scope)
        if receipt is not None:
            receipt.update(tool_attempt_id='att-followup-' + name.lower(), evidence_ids=ids)


def _dynamic(conn, packet, index, weather_entry, weather_usable, scope, budget):
    extra_tools, actions, unresolved = 0, 0, []
    def reserve_action():
        # One dynamic rule pass consumes one replan only if it actually selects follow-up work.
        budget.check_time()
        if not actions:
            budget.reserve_replan()

    records = list_checks(conn, **scope)
    for record in records:
        if not record.check.name.startswith('POLICY_'):
            continue
        # UNRESOLVED alone means semantic support is pending, not that another retrieval is useful.
        missing = not record.questions or any(q.gap or not q.excerpts for q in record.questions)
        if not missing:
            continue
        name = record.check.name
        reserve_action()
        if index is None:
            _decision(conn, scope, 'REQUEST_CLARIFICATION', 'Policy passage is missing and no validated index is available.',
                      name, record.check.evidence_ids)
            unresolved.append(f'{name}: clarification required; policy passage unavailable')
        else:
            _decision(conn, scope, 'RETRIEVE_POLICY', 'A required policy question has missing or omitted source context.',
                      name, record.check.evidence_ids)
            authorize_tool(WorkflowMode.DYNAMIC_ADAPTIVE_WORKFLOW, 'policy_retrieval')
            _policy_followup(conn, packet, index, name, scope, budget)
            budget.check_time()
            extra_tools += 1
        actions += 1
    if is_material(packet.arithmetic) or packet.arithmetic.unresolved:
        reserve_action()
        _decision(conn, scope, 'REQUEST_CLARIFICATION', 'Invoice arithmetic is inconsistent or required calculation inputs are missing.',
                  'ARITHMETIC', [e.evidence_id for e in packet.evidence if e.kind == 'DERIVED_ARITHMETIC'])
        unresolved.append('ARITHMETIC: clarification required for inconsistent or incomplete invoice values')
        actions += 1
    if not weather_usable:
        reserve_action()
        _decision(conn, scope, 'REQUEST_CLARIFICATION', 'Core weather evidence is unavailable; seek independent incident evidence.',
                  'WEATHER', [weather_entry.evidence_id])
        unresolved.append('WEATHER: clarification required for unavailable incident context')
        actions += 1
    if not actions:
        budget.check_time()
        _decision(conn, scope, 'NO_FOLLOWUP', 'No actionable source-availability or arithmetic gap was found; semantic checks remain separate.')
    return extra_tools, int(bool(actions)), unresolved


def run_engine(mode: WorkflowMode, packet: EvidencePacket, client: ModelClient, *, case_id: str, run_id: str,
               conn: sqlite3.Connection | None = None, claim: ClaimInput | None = None, index: PolicyIndex | None = None,
               weather_mode: ProvenanceMode = ProvenanceMode.REPLAYED, max_active_seconds: int = 120,
               max_tokens: int = 36000, max_replans: int = 2, max_tool_attempts: int = 8,
               budget: RunBudget | None = None) -> InvestigationResult:
    """Reserve the same shared limits before any mode-specific operation or recommendation."""
    mode = WorkflowMode(mode)
    verify_seal(packet)
    masker_for_packet(packet)
    scope = dict(case_id=case_id, run_id=run_id)
    if mode != WorkflowMode.ONE_PASS_BASELINE:
        claim = _context(conn, packet, claim, mode, scope)
        if index is not None and (index.policy_id, index.policy_version) != (packet.policy_id, packet.policy_version):
            raise ValueError('follow-up policy index does not match the prepared policy/version')
        if index is not None:
            declared = [a.provenance.get('source_sha256') for a in packet.tool_attempts
                        if a.tool_name == 'policy_retrieval']
            if any(value is not None and value != index.provenance.get('source_sha256') for value in declared):
                raise ValueError('follow-up index source hash does not match sealed preparation')
    preparation = len(packet.tool_attempts)
    if budget is None:
        if max_tool_attempts < preparation:
            raise ValueError('tool limit cannot cover the already completed preparation')
        budget = RunBudget(max_replans=max_replans, max_tool_attempts=max_tool_attempts,
            max_active_seconds=max_active_seconds, max_tokens=max_tokens,
            counters=BudgetCounters(tool_attempts=preparation, tokens_used=0,
                                   active_ms=sum(a.latency_ms for a in packet.tool_attempts)))
    elif budget.snapshot().tool_attempts < preparation:
        raise ValueError('shared budget must include completed preparation')
    tool = None
    try:
        budget.check_time()
        signals = packet_signals(packet)
        if signals:
            return security_review_result(packet, case_id=case_id, run_id=run_id,
                workflow_mode=mode, budget=budget, signals=signals)
        if mode == WorkflowMode.ONE_PASS_BASELINE:
            return run_baseline(packet, client, case_id=case_id, run_id=run_id,
                max_active_seconds=max_active_seconds, max_tokens=max_tokens, budget=budget)
        authorize_tool(mode, 'weather')
        tool, weather_entry, usable = _weather(conn, claim, ProvenanceMode(weather_mode), scope, budget)
        # Preserve a completed response before observing expiry; it must not fund another call.
        budget.check_time()
        signals = packet_signals(packet, list_evidence(conn, **scope))
        if signals:
            result = security_review_result(packet, case_id=case_id, run_id=run_id,
                workflow_mode=mode, budget=budget, signals=signals)
            return result.model_copy(update={'weather': tool.model_dump(mode='json')})
        gaps = []
        if mode == WorkflowMode.DYNAMIC_ADAPTIVE_WORKFLOW:
            _, _, gaps = _dynamic(conn, packet, index, weather_entry, usable, scope, budget)
        if not usable:
            gaps.append('WEATHER: regional wind context unavailable; human review needs independent evidence')
        entries = list_evidence(conn, **scope)
        questions = [q for r in list_checks(conn, **scope) for q in r.questions]
        result = run_recommendation(packet, client, case_id=case_id, run_id=run_id, workflow_mode=mode,
            evidence=entries, questions=questions, max_active_seconds=max_active_seconds,
            max_tokens=max_tokens, budget=budget)
        unresolved = list(dict.fromkeys([*result.unresolved_issues, *gaps]))
        warnings = [f'Budget accounting limitation: {note}' for note in budget.limitations]
        return result.model_copy(update={'unresolved_issues': unresolved,
            'triage_outcome': decide_outcome(packet.arithmetic, unresolved),
            'validation_errors': list(dict.fromkeys([*result.validation_errors, *warnings])),
            'weather': tool.model_dump(mode='json'), 'counters': budget.snapshot()})
    except BudgetExceeded:
        from adjudicator.workflows.baseline import partial_result
        return partial_result(packet, case_id=case_id, run_id=run_id, workflow_mode=mode,
                              budget=budget, weather=tool.model_dump(mode='json') if tool is not None else None)

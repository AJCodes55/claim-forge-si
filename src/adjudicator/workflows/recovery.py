"""Explicit interruption recovery: preserve work and return to review without I/O."""
import hashlib
import json
import math
import uuid

from pydantic import TypeAdapter

from adjudicator.contracts.enums import ExecutionState, StopReason
from adjudicator.contracts.schemas import Finding, Id, InvestigationResult, utcnow
from adjudicator.ingestion.errors import Conflict
from adjudicator.ingestion.intake import _save_state, load_case
from adjudicator.retrieval.questions import EXCLUSION_FACTS
from adjudicator.storage.assessments import list_assessments
from adjudicator.storage.db import transaction
from adjudicator.storage.execution import event, execution_context, list_calls, load_execution, now, write_call, write_record
from adjudicator.storage.ledger import _validate_result, list_evidence, load_packet
from adjudicator.workflows.baseline import decide_outcome, is_material, rule_m2
from adjudicator.workflows.durable import ExecutionSession
from adjudicator.workflows.states import transition


def recover_case(conn, *, case_id, run_id, expected_case_version, recovery_id, lease_clock=None):
    """Idempotent fenced takeover of expired/failed work; never dispatch/replay calls.

    A pending call may have executed externally. Preserve its reservations and
    record UNKNOWN rather than promise exactly-once execution. Controlled further
    investigation is a later explicit human action using the saved remaining limits.
    """
    case_id, run_id, recovery_id = [TypeAdapter(Id).validate_python(v) for v in (case_id, run_id, recovery_id)]
    if type(expected_case_version) is not int or expected_case_version < 1:
        raise ValueError('recovery needs a positive current case version')
    fingerprint = hashlib.sha256(json.dumps({'operation': 'RECOVER', 'case_id': case_id, 'run_id': run_id,
        'version': expected_case_version, 'recovery_id': recovery_id}, sort_keys=True).encode()).hexdigest()
    with transaction(conn):
        previous = conn.execute('SELECT request_hash,response_json FROM actions WHERE case_id=? AND action_id=?',
                                (case_id, recovery_id)).fetchone()
        if previous:
            if previous[0] != fingerprint:
                raise Conflict('recovery action ID was already used for a different request')
            try:
                saved = InvestigationResult.model_validate_json(previous[1])
                if (saved.case_id, saved.run_id) != (case_id, run_id):
                    raise ValueError('scope')
                _validate_result(conn, saved)
            except ValueError:
                raise Conflict('recorded recovery response is incompatible or corrupt') from None
            return saved
        case = load_case(conn, case_id)
        record = load_execution(conn, case_id=case_id, run_id=run_id)
        if ((case.run_id, case.version, case.confirmed_invoice_version) !=
                (run_id, expected_case_version, record.invoice_version)
                or case.version != record.case_version
                or case.counters != record.budget.counters
                or case.execution_state not in (ExecutionState.INVESTIGATING, ExecutionState.FAILED)
                or record.status not in ('ACTIVE', 'FAILED')):
            raise Conflict('recovery requires the current interrupted case version/run and budget')
        at = now(lease_clock)
        if at < record.heartbeat_at:
            raise Conflict('wall clock moved backwards; execution cannot be recovered safely')
        if record.status == 'ACTIVE' and at < record.expires_at:
            raise Conflict('worker lease is still live; recovery cannot steal active execution')
        calls = list_calls(conn, case_id=case_id, run_id=run_id)
        pending = [c for c in calls if c.status == 'PENDING']
        counters = record.budget.counters
        if (sum(c.kind == 'MODEL' for c in calls) != counters.model_calls
                or sum(c.kind == 'TOOL' for c in calls) != counters.tool_attempts
                or len([c for c in pending if c.kind == 'MODEL']) != len(record.budget.pending_outputs)):
            raise Conflict('call journal and budget reservations disagree; manual recovery required')
        # Charge the uncertain active interval through lease expiry, not arbitrary
        # downtime after expiry. This can overcharge a crash, but cannot reset time.
        extra_ms = math.ceil(max(0, min(at, record.expires_at) - record.heartbeat_at) * 1000)
        unknown = record.budget.unknown_usage or any(c.kind == 'MODEL' for c in pending)
        counters = counters.model_copy(update={'active_ms': counters.active_ms + extra_ms,
            'tokens_used': None if unknown else counters.tokens_used})
        reason = record.budget.stop_reason or (StopReason.BUDGET_TIME_EXHAUSTED
            if counters.active_ms >= record.budget.limits.max_active_seconds * 1000
            else StopReason.RECOVERY_REVIEW_REQUIRED)
        state = record.budget.model_copy(update={'counters': counters, 'unknown_usage': unknown, 'stop_reason': reason})
        if case.execution_state == ExecutionState.FAILED:
            case = _save_state(conn, transition(case, ExecutionState.INVESTIGATING, recovering=True,
                version=case.version + 1, counters=counters, updated_at=utcnow()), case.version)
        else:
            case = _save_state(conn, case.model_copy(update={'counters': counters}), case.version)
        recovered = record.model_copy(update={'fence': record.fence + 1, 'owner': uuid.uuid4().hex,
            'status': 'ACTIVE', 'case_version': case.version, 'heartbeat_at': at, 'expires_at': at + 30, 'budget': state})
        write_record(conn, recovered)
        for call in pending:
            write_call(conn, call.model_copy(update={'status': 'INTERRUPTED_UNKNOWN', 'completed_at': at}))
            from adjudicator.storage.traces import call_trace
            call_trace(conn,recovered,call.model_copy(update={'status':'INTERRUPTED_UNKNOWN','completed_at':at}),'CALL_UNKNOWN',at)
        session = ExecutionSession(conn, recovered, clock=lease_clock)
        with execution_context(session):
            packet = load_packet(conn, case_id=case_id, run_id=run_id)
            unresolved = ['Interrupted execution recovered without repeating external calls; human review required.']
            if unknown:
                unresolved.append('Interrupted model usage is unknown; output reservations are retained and further model calls are blocked.')
            candidate = record.validated_result
            if candidate is not None:
                _validate_result(conn, candidate)
                if (candidate.case_id, candidate.run_id, candidate.case_version) != (case_id, run_id, record.case_version):
                    # FAILED cleanup increments the case version after candidate persistence.
                    if not (record.status == 'FAILED' and candidate.case_version == record.case_version - 1
                            and (candidate.case_id, candidate.run_id) == (case_id, run_id)):
                        raise Conflict('validated recovery checkpoint is bound to a different execution')
                findings = candidate.findings
                weather = candidate.weather
                unresolved = list(dict.fromkeys([*candidate.unresolved_issues, *unresolved]))
                signals = candidate.security_signals
            else:
                audits = list_assessments(conn, case_id=case_id, run_id=run_id)
                findings = list({a.finding.finding_id: a.finding for a in audits if a.support_status == 'SUPPORTED'}.values())
                from adjudicator.verification.service import _m1_finding
                if is_material(packet.arithmetic):
                    findings.insert(0, _m1_finding(packet))
                entries = list_evidence(conn, case_id=case_id, run_id=run_id)
                from adjudicator.storage.checks import get_check
                current_weather = get_check(conn, case_id=case_id, run_id=run_id, name='WEATHER').check.evidence_ids
                weather = next(({'data': e.payload.get('data'), 'status': e.status.value,
                    'provenance_mode': e.provenance_mode.value, 'limitations': e.limitations}
                    for e in entries if e.kind == 'WEATHER_CONTEXT' and e.evidence_id in current_weather), None)
                from adjudicator.security.injection import packet_signals
                signals = packet_signals(packet, entries)
                unresolved += packet.arithmetic.unresolved
            from adjudicator.security.injection import packet_signals
            from adjudicator.verification.service import _check_gaps
            signals = list(dict.fromkeys([*signals,
                *packet_signals(packet, list_evidence(conn, case_id=case_id, run_id=run_id))]))
            unresolved = list(dict.fromkeys([*unresolved, *_check_gaps(conn, {'case_id': case_id, 'run_id': run_id})]))
            m2 = rule_m2(packet)
            material = [m2] if m2 else []
            if m2 and not any(f.finding_id == 'rule-m2' for f in findings):
                findings = [Finding(finding_id='rule-m2', category='INCONSISTENCY', summary=m2[:600],
                                    evidence_ids=['ev_decl']), *findings]
            # Reuse the existing M3 condition on already saved supported audits;
            # recovery cannot fabricate another model support judgment.
            import re
            stated = any(re.search(p, packet.claim_view.get('narrative', ''), re.I) for p in EXCLUSION_FACTS)
            if stated and any(f.category == 'EXCLUSION' and all(c.support_status == 'SUPPORTED' for c in f.citations)
                              and f.citations for f in findings):
                material.append('Previously verified excluded cause remains subject to investigation (M3).')
            from adjudicator.workflows.baseline import PROMPT_VERSION
            result = InvestigationResult(case_id=case_id, run_id=run_id, case_version=case.version,
                workflow_mode=case.workflow_mode, packet_hash=packet.packet_hash,
                triage_outcome=decide_outcome(packet.arithmetic, unresolved, material), findings=findings,
                arithmetic=packet.arithmetic, weather=weather, unresolved_issues=unresolved,
                security_signals=signals, stop_reason=reason, counters=counters,
                prompt_version=candidate.prompt_version if candidate else PROMPT_VERSION,
                model_id=candidate.model_id if candidate else None,
                model_proposed_outcome=candidate.model_proposed_outcome if candidate else None,
                validation_errors=[*(candidate.validation_errors if candidate else []),
                    'Recovery preserves conservative reservations; exactly-once external execution is not claimed.'])
            event(conn, recovered, 'RECOVERED', at)
            from adjudicator.workflows.investigation import _review_gate
            _review_gate(conn, case, result)
            conn.execute('INSERT INTO actions VALUES (?,?,?,?)',
                         (case_id, recovery_id, fingerprint, result.model_dump_json()))
            return result

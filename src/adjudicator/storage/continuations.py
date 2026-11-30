"""Human approval queue and lineage; text never chooses tool permissions."""
import hashlib

from adjudicator.contracts.schemas import ContinuationRecord, ReviewAction
from adjudicator.ingestion.errors import Conflict
from adjudicator.security.injection import screen
from adjudicator.storage.checks import list_checks
from adjudicator.storage.execution import list_calls, load_execution, source_input_hash
from adjudicator.storage.ledger import load_packet, load_result


def review_hash(action):
    # Preserve old review fingerprints when the additive field is absent (None).
    return hashlib.sha256(action.model_dump_json(
        exclude={'followup_checks'} if action.followup_checks is None else set()).encode()).hexdigest()


def load_continuation(conn, *, case_id, review_action_id):
    row = conn.execute('SELECT parent_run_id,child_run_id,record_json FROM continuation_requests '
                       'WHERE case_id=? AND review_action_id=?', (case_id, review_action_id)).fetchone()
    if row is None:
        raise Conflict('saved human continuation request not found')
    try:
        record = ContinuationRecord.model_validate_json(row[2])
    except ValueError:
        raise Conflict('continuation record is incompatible or corrupt') from None
    if (record.case_id, record.review_action_id, record.parent_run_id, record.child_run_id) != (
            case_id, review_action_id, row[0], row[1]):
        raise Conflict('continuation scope or lineage is corrupt')
    return record


def save_continuation(conn, record, *, insert=False):
    record = ContinuationRecord.model_validate(record.model_dump())
    if insert:
        conn.execute('INSERT INTO continuation_requests VALUES (?,?,?,?,?)',
                     (record.case_id, record.parent_run_id, record.child_run_id,
                      record.review_action_id, record.model_dump_json()))
    else:
        conn.execute('UPDATE continuation_requests SET record_json=? WHERE case_id=? AND review_action_id=?',
                     (record.model_dump_json(), record.case_id, record.review_action_id))


def validate_allowance(conn, case_id, run_id):
    record = load_execution(conn, case_id=case_id, run_id=run_id)
    result = load_result(conn, case_id=case_id, run_id=run_id)
    state = record.budget
    calls = list_calls(conn, case_id=case_id, run_id=run_id)
    if (record.status != 'REVIEW' or state.unknown_usage or state.pending_outputs
            or state.counters.tokens_used is None
            or any(c.status == 'PENDING' for c in calls)
            or result.security_signals
            or state.stop_reason not in (None, 'RECOVERY_REVIEW_REQUIRED')):
        raise Conflict('continuation needs a completed, safe review checkpoint with known remaining allowance')
    # Counts alone cannot prove a saved allowance: reconcile the immutable
    # result and each known completed model receipt before authorizing more work.
    if result.counters != state.counters:
        raise Conflict('saved result and cumulative allowance disagree')
    if record.source_input_hash is None or record.source_input_hash != source_input_hash(conn, case_id):
        raise Conflict('original claim input binding is missing or changed; manual handling required')
    used = 0
    for call in calls:
        if call.kind != 'MODEL':
            continue
        response = call.response
        if call.status == 'COMPLETED' and response == {'dispatch': 'NOT_STARTED'}:
            continue
        if (call.status != 'COMPLETED' or not isinstance(response, dict)
                or response.get('usage_known') is not True
                or type(response.get('total_tokens')) is not int or response['total_tokens'] < 0):
            raise Conflict('model receipt cannot prove known usage')
        used += response['total_tokens']
    if used != state.counters.tokens_used or sum(c.reserved_output for c in calls) != state.counters.tokens_reserved:
        raise Conflict('model receipts and cumulative token allowance disagree')
    counters, limits = state.counters, state.limits
    if (counters.replans >= limits.max_replans or counters.tool_attempts > limits.max_tool_attempts
            or counters.active_ms >= limits.max_active_seconds * 1000 or counters.tokens_used >= limits.max_tokens):
        raise Conflict('remaining replan/tool/time/token limits do not permit continuation')
    if (sum(c.kind == 'MODEL' for c in calls) != counters.model_calls
            or sum(c.kind == 'TOOL' for c in calls) != counters.tool_attempts):
        raise Conflict('parent receipts and cumulative counters disagree')
    return record


def selected_checks(conn, action):
    if action.followup_checks is not None:
        return list(action.followup_checks)
    # Only structured check state selects the default plan. The question is
    # untrusted context; no keyword-to-tool or free-form command parsing exists.
    selected = []
    for saved in list_checks(conn, case_id=action.case_id, run_id=action.run_id):
        check = saved.check
        if check.name in ('POLICY_COVERAGE', 'POLICY_EXCLUSIONS') and check.status != 'SATISFIED':
            selected.append(check.name)
        elif check.name == 'WEATHER' and check.status in ('PENDING', 'FAILED'):
            selected.append(check.name)
        elif check.name.startswith('POLICY_') and check.status != 'SATISFIED' and (not saved.questions or any(q.gap or not q.excerpts for q in saved.questions)):
            selected.append(check.name)
    return selected


def queue_continuation(conn, case, action, *, legacy=False):
    if screen(action.followup_question):
        raise Conflict('follow-up text requires manual security handling')
    record = validate_allowance(conn, case.case_id, case.run_id)
    if (record.invoice_version != case.confirmed_invoice_version or record.budget.counters != case.counters
            or record.case_version != action.expected_case_version):
        raise Conflict('review budget/version no longer matches its saved execution')
    if load_result(conn, case_id=case.case_id, run_id=case.run_id).workflow_mode != case.workflow_mode:
        raise Conflict('saved case and original workflow mode disagree')
    checks = selected_checks(conn, action)
    # A human may explicitly request an explanation of an existing mismatch.
    # This singleton plan reads saved Decimal results; it never repeats a tool
    # or allows question text to select operations. Mixed scopes are rejected.
    invoice_only = checks == ['ARITHMETIC']
    if 'ARITHMETIC' in checks and (not invoice_only or load_result(
            conn, case_id=case.case_id, run_id=case.run_id).arithmetic.status != 'MISMATCH'):
        raise Conflict('invoice clarification requires a saved mismatch and an invoice-only plan')
    current = {c.check.name: c for c in list_checks(conn, case_id=case.case_id, run_id=case.run_id)}
    if not invoice_only and any(current[name].check.status == 'SATISFIED' for name in checks):
        raise Conflict('completed checks cannot be silently dispatched again')
    minimum_tools = sum(name == 'WEATHER' or (name.startswith('POLICY_') and
        (not current[name].questions or any(q.gap or not q.excerpts for q in current[name].questions))) for name in checks)
    if minimum_tools > record.budget.limits.max_tool_attempts - record.budget.counters.tool_attempts:
        raise Conflict('remaining tool allowance cannot cover the approved source plan')
    child = 'resume-' + hashlib.sha256((case.case_id + '\0' + action.action_id).encode()).hexdigest()[:24]
    queued = ContinuationRecord(case_id=case.case_id, parent_run_id=case.run_id, child_run_id=child,
        review_action_id=action.action_id, approved_case_version=case.version if legacy else case.version + 1,
        invoice_version=case.confirmed_invoice_version, packet_hash=record.packet_hash,
        review_hash=review_hash(action), selected_checks=checks, approved_budget=record.budget, status='QUEUED')
    save_continuation(conn, queued, insert=True)
    return queued


def ensure_queue(conn, case, review_action_id):
    exists = conn.execute('SELECT 1 FROM continuation_requests WHERE case_id=? AND review_action_id=?',
                          (case.case_id, review_action_id)).fetchone()
    if exists:
        return load_continuation(conn, case_id=case.case_id, review_action_id=review_action_id)
    # Upgrade a genuine old saved follow-up only with its original action hash,
    # current version and durable budgets; never invent missing legacy limits.
    if not case.review_history:
        raise Conflict('no saved human evidence request')
    action = case.review_history[-1]
    prior = conn.execute('SELECT request_hash,response_json FROM actions WHERE case_id=? AND action_id=?',
                         (case.case_id, review_action_id)).fetchone()
    if (action.action_id != review_action_id or action.decision != 'REQUEST_MORE_EVIDENCE'
            or action.run_id != case.run_id or case.version != action.expected_case_version + 1
            or prior is None or prior[0] != review_hash(action)):
        raise Conflict('legacy follow-up cannot prove its approval/version')
    return queue_continuation(conn, case, action, legacy=True)


def finish_continuation(conn, case_id, child_run_id):
    row = conn.execute('SELECT review_action_id FROM continuation_requests WHERE case_id=? AND child_run_id=?',
                       (case_id, child_run_id)).fetchone()
    if row:
        record = load_continuation(conn, case_id=case_id, review_action_id=row[0])
        if record.status != 'RUNNING':
            raise Conflict('continuation is no longer the active human request')
        save_continuation(conn, record.model_copy(update={'status': 'DONE'}))


def continuation_for_run(conn, case_id, run_id):
    row = conn.execute('SELECT review_action_id FROM continuation_requests WHERE case_id=? AND child_run_id=?',
                       (case_id, run_id)).fetchone()
    return load_continuation(conn, case_id=case_id, review_action_id=row[0]) if row else None


def cancel_continuations(conn, case_id, run_id):
    rows = conn.execute('SELECT review_action_id FROM continuation_requests WHERE case_id=? AND (parent_run_id=? OR child_run_id=?)',
                        (case_id, run_id, run_id)).fetchall()
    for (action_id,) in rows:
        record = load_continuation(conn, case_id=case_id, review_action_id=action_id)
        if (record.status == 'QUEUED' and record.parent_run_id == run_id) or (record.status == 'RUNNING' and record.child_run_id == run_id):
            save_continuation(conn, record.model_copy(update={'status': 'CANCELLED'}))

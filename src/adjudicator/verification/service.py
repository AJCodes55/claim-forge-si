"""Common result postprocessing; semantic audits stay separate from factual evidence."""
import math
import time

from adjudicator.contracts.schemas import InvestigationResult
from adjudicator.storage.assessments import save_assessment
from adjudicator.storage.ledger import LedgerError, list_evidence, load_packet
from adjudicator.verification.policy import assess_policy_finding, is_policy_finding
from adjudicator.workflows.baseline import decide_outcome


def validate_policy_result(conn, result: InvestigationResult, index, *, client=None,
                           remaining_tokens: int = 0, deadline_s: float = 0):
    """Assess policy assertions within caller allowance; baseline supplies no semantic client."""
    if (type(remaining_tokens) is not int or remaining_tokens < 0 or type(deadline_s) not in (int, float)
            or not math.isfinite(deadline_s) or deadline_s < 0):
        raise ValueError("verification allowance must be finite and nonnegative")
    result = InvestigationResult.model_validate(result.model_dump())
    scope = dict(case_id=result.case_id, run_id=result.run_id)
    packet = load_packet(conn, **scope)
    if result.packet_hash != packet.packet_hash or result.arithmetic != packet.arithmetic:
        raise LedgerError("result does not match its verification packet")
    entries = list_evidence(conn, **scope)
    started = time.monotonic()
    retained, audits, unresolved, errors = [], [], list(result.unresolved_issues), list(result.validation_errors)
    allowance = remaining_tokens
    for finding in result.findings:
        if not is_policy_finding(finding, entries):
            retained.append(finding)
            continue
        audit = assess_policy_finding(finding, packet=packet, entries=entries, index=index, **scope,
            client=client, remaining_tokens=allowance, deadline_s=max(0, deadline_s - (time.monotonic() - started)))
        save_assessment(conn, audit)
        audits.append(audit)
        # Unknown consumption cannot safely fund another verification call in this batch.
        allowance = 0 if audit.counters.tokens_used is None else max(0, allowance - audit.counters.tokens_used)
        if audit.support_status == "SUPPORTED":
            retained.append(audit.finding)
            pending = f"finding {finding.finding_id}: policy support requires verification"
            unresolved = [issue for issue in unresolved if issue != pending]
        else:
            unresolved.append(f"finding {finding.finding_id}: policy support {audit.support_status}: {audit.rationale}")
        errors.extend(audit.validation_errors)
    used = [a.counters.tokens_used for a in audits if a.counters.model_calls]
    tokens = None if result.counters.tokens_used is None or any(n is None for n in used) else result.counters.tokens_used + sum(used)
    counters = result.counters.model_copy(update={
        "model_calls": result.counters.model_calls + sum(a.counters.model_calls for a in audits), "tokens_used": tokens,
        "tokens_reserved": result.counters.tokens_reserved + sum(a.counters.tokens_reserved for a in audits),
        "active_ms": result.counters.active_ms + int((time.monotonic() - started) * 1000)})
    validated = result.model_copy(update={"findings": retained, "unresolved_issues": unresolved, "validation_errors": errors,
        "counters": counters, "triage_outcome": decide_outcome(packet.arithmetic, unresolved)})
    return InvestigationResult.model_validate(validated.model_dump()), audits

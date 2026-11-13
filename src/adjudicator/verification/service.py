"""Common result postprocessing; semantic audits stay separate from factual evidence."""
import math
import re
import time

from adjudicator.contracts.schemas import Finding, InvestigationResult, RequiredCheck
from adjudicator.retrieval.questions import EXCLUSION_FACTS
from adjudicator.storage.assessments import save_assessment
from adjudicator.storage.checks import CHECK_NAMES, SEMANTIC_CHECKS, get_check, record_check
from adjudicator.storage.ledger import LedgerError, LedgerNotFound, list_evidence, load_packet
from adjudicator.verification.policy import assess_policy_finding, is_policy_finding
from adjudicator.workflows.baseline import MATERIAL_USD, decide_outcome, is_material, rule_m2
from adjudicator.workflows.budget import BudgetExceeded, RunBudget


def _check_gaps(conn, scope) -> list[str]:
    """PLAN 2I: READY needs every registry check SATISFIED; a missing record is a gap, never a pass."""
    gaps = []
    for name in CHECK_NAMES:
        try:
            check = get_check(conn, name=name, **scope).check
        except LedgerNotFound:
            gaps.append(f"{name}: required check was not recorded in this run")
            continue
        if check.status != "SATISFIED":
            gaps.append(f"{name}: {check.status}: {check.note or 'no usable evidence'}")
    return gaps


def _complete_semantic_checks(conn, scope, audits) -> None:
    """Mark coverage/exclusions SATISFIED only when supported findings cite every section the check retrieved."""
    for name, categories in SEMANTIC_CHECKS.items():
        # Only NO_EXCLUSION completes C4; a supported EXCLUSION fires M3 instead (D-044).
        hits = [a for a in audits if a.support_status == "SUPPORTED" and a.finding.category in categories - {"EXCLUSION"}]
        try:
            current = get_check(conn, name=name, **scope)
        except LedgerNotFound:
            continue  # reported by _check_gaps as unrecorded
        required = {c.section for q in current.questions for c in q.excerpts}
        cited = {c.section for a in hits for c in a.finding.citations}
        if not hits or not required or not required <= cited or current.check.status == "SATISFIED":
            continue
        evidence = list(dict.fromkeys([*current.check.evidence_ids, *(c.evidence_id for a in hits for c in a.finding.citations)]))
        record_check(conn, RequiredCheck(name=name, status="SATISFIED", evidence_ids=evidence,
            note="Supported by the citation checker: " + ", ".join(a.verification_id for a in hits)),
            attempt_id="att-verify-" + name.lower().replace("_", "-"), expected_revision=current.revision, **scope)


def _m1_finding(packet) -> Finding:
    # The flag's explanation comes from deterministic arithmetic, never from model prose.
    parts = [f"{c.check_id} stated {c.stated} vs expected {c.expected}" for c in packet.arithmetic.checks
             if abs(c.difference) > MATERIAL_USD]
    return Finding(finding_id="rule-m1", category="INCONSISTENCY", evidence_ids=["ev_arith"],
                   summary=f"Rule M1 (difference above ${MATERIAL_USD}): " + "; ".join(parts)[:540])


def validate_policy_result(conn, result: InvestigationResult, index, *, client=None,
                           remaining_tokens: int = 0, deadline_s: float = 0, budget: RunBudget | None = None):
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
        # D-042: only coverage/exclusion assertions complete a check; others get a location-only audit and are
        # removed (FR09). Period/deductible are code checks, so dropping these findings hides no open question.
        in_scope = any(finding.category in names for names in SEMANTIC_CHECKS.values())
        if not in_scope:
            audit = assess_policy_finding(finding, packet=packet, entries=entries, index=index, **scope, budget=budget)
            save_assessment(conn, audit)
            audits.append(audit)
            pending = f"finding {finding.finding_id}: policy support requires verification"
            unresolved = [issue for issue in unresolved if issue != pending]
            errors.append(f"finding {finding.finding_id} ({finding.category}) removed: only coverage and exclusion "
                          "policy findings are verified; period, deductible and arithmetic are checked in code")
            continue
        audit = assess_policy_finding(finding, packet=packet, entries=entries, index=index, **scope,
            client=client, remaining_tokens=allowance, deadline_s=max(0, deadline_s - (time.monotonic() - started)),
            budget=budget)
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
    stop_reason = result.stop_reason
    if budget is not None:
        try:
            budget.check_time()
        except BudgetExceeded as exc:
            stop_reason = exc.reason  # preserve checked partial findings and route the exhausted run to review
        # One controller already settled each call; adding individual audit counters would double charge it.
        counters = budget.snapshot()
        errors = list(dict.fromkeys([*errors, *[f"Budget accounting limitation: {item}" for item in budget.limitations]]))
        if budget.reason is not None:
            stop_reason = budget.reason
            unresolved.append(f"Investigation stopped on shared budget: {budget.reason}")
    _complete_semantic_checks(conn, scope, audits)
    unresolved = list(dict.fromkeys([*unresolved, *_check_gaps(conn, scope)]))
    if is_material(packet.arithmetic) and not any(f.finding_id == "rule-m1" for f in retained):
        retained.insert(0, _m1_finding(packet))
    # D-047: M3 needs the narrative itself to name an excluded cause (guideline M3: stated, not guessed) as well
    # as checker support; the checker alone misread the weather-conditions exclusion as excluding wind.
    # shortcut: any excluded-cause term counts, not only the cited clause's term; refine if a mismatch is seen.
    stated = any(re.search(p, packet.claim_view.get("narrative", ""), re.I) for p in EXCLUSION_FACTS)
    supported_exclusions = [a for a in audits if a.support_status == "SUPPORTED" and a.finding.category == "EXCLUSION"]
    material = [f"Rule M3: the citation checker supported excluded cause in finding {a.finding.finding_id}"
                for a in supported_exclusions if stated]
    errors += [f"finding {a.finding.finding_id}: M3 not applied; checker supported an excluded cause but the "
               "narrative names none" for a in supported_exclusions if not stated]
    m2 = rule_m2(packet)
    if m2:
        material.insert(0, m2)
        if not any(f.finding_id == "rule-m2" for f in retained):
            retained.insert(0, Finding(finding_id="rule-m2", category="INCONSISTENCY", summary=m2[:600],
                                       evidence_ids=["ev_decl"]))
    validated = result.model_copy(update={"findings": retained, "unresolved_issues": unresolved, "validation_errors": errors,
        "counters": counters, "stop_reason": stop_reason, "triage_outcome": decide_outcome(packet.arithmetic, unresolved, material)})
    return InvestigationResult.model_validate(validated.model_dump()), audits

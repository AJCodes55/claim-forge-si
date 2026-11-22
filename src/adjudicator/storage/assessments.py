"""Immutable semantic-assessment audits, separate from factual source evidence."""
import json
import sqlite3
from adjudicator.storage.execution import assert_execution_write

from adjudicator.contracts.schemas import FindingSupportAssessment, InvestigationResult
from adjudicator.storage.db import transaction
from adjudicator.storage.ledger import LedgerConflict, LedgerError, LedgerNotFound, get_evidence, list_evidence, load_packet


def _canonical(value) -> str:
    return json.dumps(value.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))


def _source(entry, packet) -> None:
    payload = entry.payload
    page = payload.get("page_number")
    if (entry.kind != "POLICY_EXCERPT" or entry.status != "OK" or type(page) is not int or page < 1
            or not payload.get("chunk_id") or not isinstance(payload.get("text"), str) or not payload["text"]
            or entry.source_ref != f"{packet.policy_id}@{packet.policy_version}#p{page}"):
        raise LedgerError("assessment context is not usable evidence from the run's policy")


def _verified_citation(conn, citation, assessment, packet) -> None:
    if citation.evidence_id not in assessment.finding.evidence_ids:
        raise LedgerError("verified citation is not among its finding evidence references")
    entry = get_evidence(conn, case_id=assessment.case_id, run_id=assessment.run_id, evidence_id=citation.evidence_id)
    _source(entry, packet)
    if ((citation.policy_id, citation.policy_version) != (packet.policy_id, packet.policy_version)
            or (citation.page_number, citation.chunk_id) != (entry.payload["page_number"], entry.payload["chunk_id"])
            or (citation.section is not None and citation.section != entry.payload.get("section"))
            or " ".join(citation.excerpt.split()) not in " ".join(entry.payload["text"].split())):
        raise LedgerError("verified citation does not match its scoped policy source")
    if not assessment.source_hash:
        raise LedgerError("verified citation has no recorded source hash")


def _validate(conn, assessment) -> None:
    from adjudicator.verification.policy import finding_key
    scope = dict(case_id=assessment.case_id, run_id=assessment.run_id)
    packet = load_packet(conn, **scope)
    if assessment.packet_hash != packet.packet_hash or assessment.finding_key != finding_key(assessment.finding):
        raise LedgerError("assessment does not match its sealed packet or assertion")
    hashes = {a.provenance["source_sha256"] for a in packet.tool_attempts if a.provenance.get("source_sha256")}
    if assessment.source_hash is not None and hashes and assessment.source_hash not in hashes:
        raise LedgerError("assessment source hash does not match the sealed policy provenance")
    for evidence_id in assessment.finding.evidence_ids:
        get_evidence(conn, evidence_id=evidence_id, **scope)
    if len(set(assessment.context_evidence_ids)) != len(assessment.context_evidence_ids):
        raise LedgerError("assessment context contains duplicate evidence IDs")
    for evidence_id in assessment.context_evidence_ids:
        _source(get_evidence(conn, evidence_id=evidence_id, **scope), packet)
    if assessment.fact_evidence_ids or assessment.fact_context_hash is not None:
        from adjudicator.verification.policy import fact_context_hash
        facts = [get_evidence(conn, evidence_id=eid, **scope) for eid in assessment.fact_evidence_ids]
        if (any(e.kind != 'HUMAN_CLARIFICATION' or not isinstance(e.payload.get('text'), str) for e in facts)
                or fact_context_hash(facts) != assessment.fact_context_hash
                or len(set(assessment.fact_evidence_ids)) != len(assessment.fact_evidence_ids)):
            raise LedgerError("assessment human facts do not match the immutable scoped context")
    for citation in assessment.finding.citations:
        if citation.location_verified:
            _verified_citation(conn, citation, assessment, packet)
        elif citation.support_status == "SUPPORTED" or assessment.support_status == "SUPPORTED":
            raise LedgerError("an unverified citation cannot claim semantic support")


def save_assessment(conn: sqlite3.Connection, assessment: FindingSupportAssessment) -> FindingSupportAssessment:
    assessment = FindingSupportAssessment.model_validate(assessment.model_dump())
    with transaction(conn):
        assert_execution_write(conn, assessment.case_id, assessment.run_id)
        _validate(conn, assessment)
        prior = conn.execute("SELECT assessment_json FROM finding_assessments WHERE case_id=? AND run_id=? AND verification_id=?",
                             (assessment.case_id, assessment.run_id, assessment.verification_id)).fetchone()
        if prior is not None:
            if prior[0] != _canonical(assessment):
                raise LedgerConflict("verification ID is already bound to a different assessment")
            return assessment
        conn.execute("INSERT INTO finding_assessments VALUES (?,?,?,?,?)", (assessment.case_id, assessment.run_id,
                     assessment.verification_id, assessment.finding_key, _canonical(assessment)))
        from adjudicator.storage.traces import managed_trace
        managed_trace(conn,assessment.case_id,assessment.run_id,'SUPPORT_ASSESSED',
            refs={'evidence_refs':list(dict.fromkeys([*assessment.context_evidence_ids,*assessment.fact_evidence_ids]))},
            support_status=assessment.support_status,prompt_version=assessment.verifier_version
                if assessment.verifier_version in ('policy-support-v8-human-context','policy-support-v9-strict-conditions',
                    'policy-support-v10-clause-specific-no-exclusion') else 'OTHER')
    return assessment


def load_assessment(conn: sqlite3.Connection, *, case_id: str, run_id: str, verification_id: str) -> FindingSupportAssessment:
    load_packet(conn, case_id=case_id, run_id=run_id)
    row = conn.execute("SELECT finding_key, assessment_json FROM finding_assessments WHERE case_id=? AND run_id=? AND verification_id=?",
                       (case_id, run_id, verification_id)).fetchone()
    if row is None:
        raise LedgerNotFound("finding assessment not found")
    try:
        assessment = FindingSupportAssessment.model_validate_json(row[1])
    except ValueError as exc:
        raise LedgerError("stored finding assessment is invalid") from exc
    if (assessment.case_id, assessment.run_id, assessment.verification_id, assessment.finding_key) != (case_id, run_id, verification_id, row[0]):
        raise LedgerError("stored finding assessment does not match its scope or assertion")
    _validate(conn, assessment)
    return assessment


def list_assessments(conn: sqlite3.Connection, *, case_id: str, run_id: str) -> list[FindingSupportAssessment]:
    load_packet(conn, case_id=case_id, run_id=run_id)
    rows = conn.execute("SELECT verification_id FROM finding_assessments WHERE case_id=? AND run_id=? ORDER BY verification_id",
                        (case_id, run_id)).fetchall()
    return [load_assessment(conn, case_id=case_id, run_id=run_id, verification_id=row[0]) for row in rows]


def validate_result_assessments(conn: sqlite3.Connection, result: InvestigationResult) -> None:
    from adjudicator.verification.policy import finding_key, is_policy_finding
    scope = dict(case_id=result.case_id, run_id=result.run_id)
    packet = load_packet(conn, **scope)
    if result.packet_hash != packet.packet_hash:
        raise LedgerError("result does not match the assessment run packet")
    entries, assessments = list_evidence(conn, **scope), list_assessments(conn, **scope)
    for finding in result.findings:
        if not is_policy_finding(finding, entries):
            continue
        matching = [a for a in assessments if a.finding_key == finding_key(finding) and a.finding == finding]
        claimed = any(c.location_verified or c.support_status != "UNKNOWN" or c.support_method for c in finding.citations)
        if claimed and not matching:
            raise LedgerError("claimed citation verification has no matching saved assessment")
        supported = any(a.support_status == "SUPPORTED" for a in matching)
        if not supported and (result.triage_outcome == "READY_FOR_REVIEW" or not result.unresolved_issues):
            raise LedgerError("unverified policy assertions require visible unresolved issues and human review")

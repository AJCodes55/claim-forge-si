"""Support assessments are immutable interpretation audits bound to an assertion and run."""
import json
from contextlib import closing
from pathlib import Path

import pytest

from adjudicator.contracts.enums import SupportStatus
from adjudicator.contracts.schemas import Finding, FindingSupportAssessment, PolicyCitation
from adjudicator.llm.client import FakeModelClient, ModelReply
from adjudicator.retrieval.policy import load_policy
from adjudicator.storage.assessments import (
    list_assessments, load_assessment, save_assessment, validate_result_assessments,
)
from adjudicator.storage.db import connect
from adjudicator.storage.ledger import LedgerConflict, LedgerError, LedgerNotFound, create_run
from adjudicator.workflows.baseline import build_packet, run_baseline

ROOT = Path(__file__).parents[1]
SCOPE = dict(case_id="case-assessment", run_id="run-assessment")


@pytest.fixture
def prepared():
    from adjudicator.contracts.schemas import ClaimInput
    claim = ClaimInput.model_validate_json((ROOT / "tests/fixtures/contracts/ClaimInput__structured_ready.json").read_text())
    index = load_policy(ROOT / "configs/policy_manifest.json")
    packet = build_packet(claim, index.initial_chunks(claim.policy_id, claim.policy_version), policy_provenance=index.provenance)
    return packet, index


def assessment(prepared, **changes):
    from adjudicator.verification.policy import finding_key
    packet, index = prepared
    chunk = next(c for c in packet.policy_chunks if c.section == "DEDUCTIBLE")
    eid = next(e.evidence_id for e in packet.evidence if e.payload.get("chunk_id") == chunk.chunk_id)
    citation = PolicyCitation(evidence_id=eid, policy_id=chunk.policy_id, policy_version=chunk.policy_version,
        page_number=chunk.page_number, section=chunk.section, chunk_id=chunk.chunk_id,
        excerpt=" ".join(chunk.text.split())[:100], location_verified=True,
        support_method="policy-support-v1:verify-example")
    finding = Finding(finding_id="deductible-1", category="DEDUCTIBLE", summary="A deductible provision applies.",
                      evidence_ids=[eid], citations=[citation])
    data = dict(verification_id="verify-example", **SCOPE, packet_hash=packet.packet_hash,
                finding_key=finding_key(finding), finding=finding, source_hash=index.provenance["source_sha256"],
                support_status="UNKNOWN", method="LOCATION_ONLY", verifier_version="policy-support-v1",
                rationale="Location is verified; semantic assessment was unavailable.", context_evidence_ids=[eid],
                assessed_at="2026-11-11T12:00:00Z")
    return FindingSupportAssessment.model_validate({**data, **changes})


def register(conn, prepared, **scope):
    create_run(conn, prepared[0], **(scope or SCOPE))


def test_assessment_restart_replay_and_separate_from_source_evidence(tmp_path, prepared):
    path = tmp_path / "assessments.sqlite3"
    with closing(connect(path)) as conn:
        register(conn, prepared)
        value = assessment(prepared)
        before = conn.execute("SELECT COUNT(*) FROM evidence_ledger").fetchone()[0]
        assert save_assessment(conn, value) == value
        assert save_assessment(conn, value) == value
        assert conn.execute("SELECT COUNT(*) FROM evidence_ledger").fetchone()[0] == before
    with closing(connect(path)) as conn:
        assert load_assessment(conn, verification_id=value.verification_id, **SCOPE) == value
        assert list_assessments(conn, **SCOPE) == [value]
        with pytest.raises(LedgerConflict):
            save_assessment(conn, value.model_copy(update={"rationale": "Changed assessment"}))


@pytest.mark.parametrize("change", [
    {"case_id": "wrong-case"}, {"run_id": "wrong-run"}, {"packet_hash": "0" * 64},
    {"finding_key": "0" * 64}, {"source_hash": "0" * 64}, {"context_evidence_ids": ["ev_arith"]},
    {"context_evidence_ids": ["ev_missing"]},
])
def test_assessment_rejects_scope_lineage_and_context_transfer(prepared, change):
    with closing(connect(":memory:")) as conn:
        register(conn, prepared)
        with pytest.raises(LedgerError):
            save_assessment(conn, assessment(prepared).model_copy(update=change))
        assert not list_assessments(conn, **SCOPE)


def test_assertion_and_verified_quote_cannot_be_changed(prepared):
    with closing(connect(":memory:")) as conn:
        register(conn, prepared)
        value = assessment(prepared)
        with pytest.raises(LedgerError):
            save_assessment(conn, value.model_copy(update={"finding": value.finding.model_copy(update={"summary": "No deductible applies."})}))
        citation = value.finding.citations[0].model_copy(update={"excerpt": "A fabricated phrase absent from the source"})
        from adjudicator.verification.policy import finding_key
        finding = value.finding.model_copy(update={"citations": [citation]})
        with pytest.raises(LedgerError):
            save_assessment(conn, value.model_copy(update={"finding": finding, "finding_key": finding_key(finding)}))


def test_failed_citation_can_be_audited_without_fetching_other_run(prepared):
    from adjudicator.verification.policy import finding_key
    with closing(connect(":memory:")) as conn:
        register(conn, prepared)
        value = assessment(prepared)
        failed = value.finding.citations[0].model_copy(update={"evidence_id": "ev_unknown", "location_verified": False})
        finding = value.finding.model_copy(update={"citations": [failed]})
        value = value.model_copy(update={"finding": finding, "finding_key": finding_key(finding),
                                         "validation_errors": ["citation evidence is unavailable"]})
        assert save_assessment(conn, value) == value


def mode_result(prepared, finding, *, unresolved=(), outcome="READY_FOR_REVIEW"):
    reply = ModelReply(ok=True, model_id="fake-model", content=json.dumps(dict(
        proposed_outcome="READY_FOR_REVIEW", findings=[], unresolved_issues=[])))
    result = run_baseline(prepared[0], FakeModelClient([reply]), **SCOPE)
    return result.model_copy(update={"findings": [finding], "unresolved_issues": list(unresolved), "triage_outcome": outcome})


def test_result_claimed_verification_needs_matching_saved_assessment(prepared):
    with closing(connect(":memory:")) as conn:
        register(conn, prepared)
        value = assessment(prepared)
        result = mode_result(prepared, value.finding, unresolved=["Support remains unknown"], outcome="NEEDS_INFORMATION")
        with pytest.raises(LedgerError):
            validate_result_assessments(conn, result)
        save_assessment(conn, value)
        validate_result_assessments(conn, result)
        with pytest.raises(LedgerError):
            validate_result_assessments(conn, mode_result(prepared, value.finding))
        changed = value.finding.model_copy(update={"summary": "No deductible applies."})
        with pytest.raises(LedgerError):
            validate_result_assessments(conn, mode_result(prepared, changed, unresolved=["Unknown"], outcome="NEEDS_INFORMATION"))


def test_supported_result_requires_recorded_semantic_assessment(prepared):
    with closing(connect(":memory:")) as conn:
        register(conn, prepared)
        value = assessment(prepared)
        finding = value.finding.model_copy(update={"citations": [value.finding.citations[0].model_copy(update={"support_status": SupportStatus.SUPPORTED})]})
        with pytest.raises(LedgerError):
            validate_result_assessments(conn, mode_result(prepared, finding))
        value = assessment(prepared, finding=finding, support_status="SUPPORTED", method="COURSE_MODEL",
                           model_id="fake-model", counters={"model_calls": 1, "tokens_used": 50, "tokens_reserved": 200})
        save_assessment(conn, value)
        validate_result_assessments(conn, mode_result(prepared, finding))


def test_unknown_policy_assertion_needs_visible_unresolved_reason(prepared):
    with closing(connect(":memory:")) as conn:
        register(conn, prepared)
        value = assessment(prepared)
        finding = value.finding.model_copy(update={"citations": []})
        with pytest.raises(LedgerError):
            validate_result_assessments(conn, mode_result(prepared, finding, outcome="NEEDS_INFORMATION"))
        validate_result_assessments(conn, mode_result(prepared, finding, unresolved=["Missing citations"], outcome="NEEDS_INFORMATION"))


def test_stored_assessment_scope_and_assertion_are_revalidated(prepared):
    with closing(connect(":memory:")) as conn:
        register(conn, prepared)
        value = save_assessment(conn, assessment(prepared))
        changed = value.model_copy(update={"run_id": "wrong-run"})
        conn.execute("UPDATE finding_assessments SET assessment_json=?", (changed.model_dump_json(),))
        with pytest.raises(LedgerError):
            load_assessment(conn, verification_id=value.verification_id, **SCOPE)
        with pytest.raises(LedgerNotFound):
            load_assessment(conn, verification_id="verify-missing", **SCOPE)

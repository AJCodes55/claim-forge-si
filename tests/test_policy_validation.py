"""Policy conclusions need verified support; baseline keeps its single model call."""
import json
from contextlib import closing
from pathlib import Path

import pytest

from adjudicator.contracts.enums import WorkflowMode
from adjudicator.contracts.schemas import ClaimInput, InvestigationResult
from adjudicator.llm.client import FakeModelClient, ModelReply
from adjudicator.retrieval.policy import load_policy
from adjudicator.storage.db import connect
from adjudicator.storage.ledger import create_run, load_result, save_result
from adjudicator.workflows.baseline import build_packet, run_mode

ROOT = Path(__file__).parents[1]


@pytest.fixture
def source():
    index = load_policy(ROOT / "configs/policy_manifest.json")
    claim = ClaimInput.model_validate_json((ROOT / "tests/fixtures/contracts/ClaimInput__structured_ready.json").read_text())
    chunks = index.initial_chunks(claim.policy_id, claim.policy_version)
    packet = build_packet(claim, chunks, policy_provenance=index.provenance)
    entry = next(e for e in packet.evidence if e.payload.get("section") == "DEDUCTIBLE")
    return index, claim, packet, entry


def client_for(entry, *, cite=True):
    # D-042: only coverage/exclusion findings reach the checker; the one-chunk DEDUCTIBLE section keeps context complete.
    finding = {"category": "COVERAGE", "summary": "The policy applies a deductible shown in the declarations.",
               "evidence_ids": [entry.evidence_id]}
    if cite:
        finding["citations"] = [{"evidence_id": entry.evidence_id, "excerpt": entry.payload["text"][:120]}]
    reply = {"proposed_outcome": "READY_FOR_REVIEW", "findings": [finding], "unresolved_issues": []}
    return FakeModelClient([ModelReply(ok=True, model_id="fake-model", content=json.dumps(reply), usage={"total_tokens": 900})])


def baseline(source, *, cite=True):
    index, claim, packet, entry = source
    client = client_for(entry, cite=cite)
    result = run_mode(WorkflowMode.ONE_PASS_BASELINE, packet, client, case_id=claim.case_id, run_id="run-support-test")
    return result, client


def test_model_proposes_quote_without_choosing_source_identity(source):
    result, client = baseline(source)
    assert len(client.calls) == 1 and len(result.findings) == 1
    citation = result.findings[0].citations[0]
    assert citation.page_number == 3 and citation.policy_id == source[1].policy_id
    assert not citation.location_verified and citation.support_status == "UNKNOWN"
    assert result.triage_outcome == "NEEDS_INFORMATION"


def test_missing_policy_citations_cannot_yield_ready(source):
    result, client = baseline(source, cite=False)
    assert result.findings and result.triage_outcome == "NEEDS_INFORMATION"
    assert any("support" in issue.lower() for issue in result.unresolved_issues)
    assert len(client.calls) == 1


def test_location_only_audit_survives_restart_and_unverified_claim_is_removed(source, tmp_path):
    from adjudicator.storage.assessments import list_assessments
    from adjudicator.verification.service import validate_policy_result

    result, client = baseline(source)
    path = tmp_path / "support.sqlite3"
    with closing(connect(path)) as conn:
        create_run(conn, source[2], case_id=result.case_id, run_id=result.run_id)
        validated, audits = validate_policy_result(conn, result, source[0])
        assert len(audits) == 1 and audits[0].support_status == "UNKNOWN"
        assert audits[0].finding.citations[0].location_verified
        assert not validated.findings and validated.triage_outcome == "NEEDS_INFORMATION"
        save_result(conn, validated)
    with closing(connect(path)) as conn:
        scope = {"case_id": result.case_id, "run_id": result.run_id}
        assert load_result(conn, **scope) == validated
        assert list_assessments(conn, **scope) == audits
    assert len(client.calls) == 1 and validated.counters.model_calls == 1


def test_optional_semantic_verifier_records_usage_and_retains_supported_finding(source):
    from adjudicator.storage.assessments import list_assessments
    from adjudicator.verification.service import validate_policy_result

    result, _ = baseline(source)
    result = result.model_copy(update={"unresolved_issues": [*result.unresolved_issues, "Weather evidence is still missing"]})
    verifier = FakeModelClient([ModelReply(ok=True, model_id="fake-verifier", usage={"total_tokens": 80}, content=json.dumps({
        "support_status": "SUPPORTED", "rationale": "Synthetic assessment: the cited provision supports this narrow statement.",
        "missing_conditions": []}))])
    with closing(connect(":memory:")) as conn:
        create_run(conn, source[2], case_id=result.case_id, run_id=result.run_id)
        validated, audits = validate_policy_result(conn, result, source[0], client=verifier, remaining_tokens=1000, deadline_s=10)
        assert len(validated.findings) == 1 and audits[0].support_status == "SUPPORTED"
        assert validated.findings[0].citations[0].support_status == "SUPPORTED"
        assert validated.counters.model_calls == 2 and validated.counters.tokens_used == 980
        assert "finding f0: policy support requires verification" not in validated.unresolved_issues
        assert "Weather evidence is still missing" in validated.unresolved_issues
        assert list_assessments(conn, case_id=result.case_id, run_id=result.run_id) == audits
        save_result(conn, validated)
    assert len(verifier.calls) == 1


def test_no_remaining_verifier_budget_adds_no_call(source):
    from adjudicator.verification.service import validate_policy_result

    result, _ = baseline(source)
    verifier = FakeModelClient([])
    with closing(connect(":memory:")) as conn:
        create_run(conn, source[2], case_id=result.case_id, run_id=result.run_id)
        validated, audits = validate_policy_result(conn, result, source[0], client=verifier, remaining_tokens=0, deadline_s=10)
    assert not verifier.calls and audits[0].support_status == "UNKNOWN"
    assert validated.counters.model_calls == 1 and validated.triage_outcome == "NEEDS_INFORMATION"


def test_cli_records_policy_audit_without_another_model_call(source, monkeypatch, tmp_path, capsys):
    from adjudicator import cli
    from adjudicator.settings import Settings
    from adjudicator.storage.assessments import list_assessments

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "Settings", lambda: Settings(_env_file=None, app_profile="test",
        policy_manifest_path=ROOT / "configs/policy_manifest.json"))
    client = client_for(source[3])
    monkeypatch.setattr(cli, "_live_client", lambda s: client)
    claim_path = ROOT / "tests/fixtures/contracts/ClaimInput__structured_ready.json"
    assert cli.main(["baseline", str(claim_path)]) == 0
    result = InvestigationResult.model_validate_json(capsys.readouterr().out)
    with closing(connect(tmp_path / "var/adjudicator.sqlite3")) as conn:
        audits = list_assessments(conn, case_id=result.case_id, run_id=result.run_id)
    assert len(audits) == 1 and audits[0].support_status == "UNKNOWN"
    assert not result.findings and result.triage_outcome == "NEEDS_INFORMATION"
    assert len(client.calls) == 1


def test_shared_verifier_allowance_is_consumed_across_findings(source):
    from adjudicator.verification.service import validate_policy_result

    result, _ = baseline(source)
    second = result.findings[0].model_copy(update={"finding_id": "f1"})
    result = result.model_copy(update={"findings": [result.findings[0], second]})
    verifier = FakeModelClient([ModelReply(ok=True, model_id="fake-verifier", usage={"total_tokens": 80}, content=json.dumps({
        "support_status": "SUPPORTED", "rationale": "Synthetic narrow statement is supported.", "missing_conditions": []}))])
    with closing(connect(":memory:")) as conn:
        create_run(conn, source[2], case_id=result.case_id, run_id=result.run_id)
        validated, audits = validate_policy_result(conn, result, source[0], client=verifier, remaining_tokens=80, deadline_s=10)
    assert [a.support_status for a in audits] == ["SUPPORTED", "UNKNOWN"]
    assert len(verifier.calls) == 1 and validated.counters.model_calls == 2


@pytest.mark.parametrize("deadline", [-1, float("nan"), float("inf"), "5", True])
def test_invalid_verifier_deadline_fails_before_storage(source, deadline):
    from adjudicator.verification.service import validate_policy_result

    result, _ = baseline(source)
    with pytest.raises(ValueError):
        validate_policy_result(None, result, source[0], deadline_s=deadline)


def test_unknown_verifier_usage_stops_later_verifier_calls(source):
    from adjudicator.verification.service import validate_policy_result

    result, _ = baseline(source)
    second = result.findings[0].model_copy(update={"finding_id": "f1"})
    result = result.model_copy(update={"findings": [result.findings[0], second]})
    verifier = FakeModelClient([ModelReply(ok=True, model_id="fake-verifier", usage=None, content=json.dumps({
        "support_status": "SUPPORTED", "rationale": "Synthetic narrow statement is supported.", "missing_conditions": []}))])
    with closing(connect(":memory:")) as conn:
        create_run(conn, source[2], case_id=result.case_id, run_id=result.run_id)
        validated, audits = validate_policy_result(conn, result, source[0], client=verifier, remaining_tokens=5000, deadline_s=10)
    assert [a.support_status for a in audits] == ["UNKNOWN", "UNKNOWN"]
    assert len(verifier.calls) == 1 and validated.counters.tokens_used is None

"""The default baseline uses the pinned policy; fixture overrides remain explicit."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from adjudicator import cli
from adjudicator.workflows import investigation
from adjudicator.contracts.schemas import ClaimInput, EvidencePacket, InvestigationResult
from adjudicator.settings import Settings
from adjudicator.workflows.baseline import build_packet, verify_seal

ROOT = Path(__file__).parents[1]
CLAIM = ROOT / "tests/fixtures/contracts/ClaimInput__structured_mismatch.json"


def configure(monkeypatch, tmp_path, manifest=None):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "Settings", lambda: Settings(
        _env_file=None, app_profile="test",
        policy_manifest_path=manifest or ROOT / "configs/policy_manifest.json"))


def test_baseline_default_retrieves_real_policy_and_saves_result(monkeypatch, tmp_path, capsys):
    configure(monkeypatch, tmp_path)
    packets = []
    original = investigation.run_mode

    def run(mode, packet, client, **kwargs):
        packets.append(packet)
        return original(mode, packet, client, **kwargs)

    monkeypatch.setattr(investigation, "run_mode", run)
    assert cli.main(["baseline", str(CLAIM), "--fake-model"]) == 0
    result = InvestigationResult.model_validate_json(capsys.readouterr().out)
    packet = packets[0]
    assert packet.policy_chunks and all(not c.chunk_id.startswith("syn_") for c in packet.policy_chunks)
    assert {3, 8, 9, 12, 15} <= {c.page_number for c in packet.policy_chunks}
    provenance = packet.tool_attempts[1].provenance
    assert provenance["extraction_version"] and len(provenance["source_sha256"]) == 64
    assert provenance["queries"] and provenance["chunk_ids"] == [c.chunk_id for c in packet.policy_chunks]
    restored = EvidencePacket.model_validate_json(packet.model_dump_json())
    verify_seal(restored)
    assert result.counters.model_calls == 1 and result.weather is None
    assert result.packet_hash == restored.packet_hash
    assert json.loads((tmp_path / f"var/runs/{result.run_id}.json").read_text()) == result.model_dump(mode="json")


def test_baseline_explicit_fixture_override(monkeypatch, tmp_path, capsys):
    configure(monkeypatch, tmp_path, tmp_path / "does-not-exist.json")
    chunks = ROOT / "tests/fixtures/policy_chunks_synthetic.json"
    assert cli.main(["baseline", str(CLAIM), "--chunks", str(chunks), "--fake-model"]) == 0
    result = InvestigationResult.model_validate_json(capsys.readouterr().out)
    assert result.triage_outcome == "FLAGGED_FOR_INVESTIGATION"


def test_missing_policy_returns_actionable_error_without_saved_run(monkeypatch, tmp_path, capsys):
    configure(monkeypatch, tmp_path, tmp_path / "missing.json")
    assert cli.main(["baseline", str(CLAIM), "--fake-model"]) == 2
    assert "policy" in capsys.readouterr().err.lower()
    assert not (tmp_path / "var/runs").exists()


def test_policy_version_mismatch_fails_before_model_creation(monkeypatch, tmp_path, capsys):
    configure(monkeypatch, tmp_path)
    data = json.loads(CLAIM.read_text())
    data["policy_version"] = "wrong-version"
    path = tmp_path / "claim.json"
    path.write_text(json.dumps(data))

    def forbidden_client(*args):
        raise AssertionError("model must not be created for mismatched policy")

    monkeypatch.setattr(cli, "_live_client", forbidden_client)
    assert cli.main(["baseline", str(path)]) == 2
    assert "policy" in capsys.readouterr().err.lower()
    assert not (tmp_path / "var/runs").exists()


def test_empty_fixture_override_keeps_policy_gap(monkeypatch, tmp_path, capsys):
    configure(monkeypatch, tmp_path)
    # Use a consistent invoice so a material mismatch does not take precedence over the gap.
    ready = ROOT / "tests/fixtures/contracts/ClaimInput__structured_ready.json"
    data = json.loads(ready.read_text())
    path = tmp_path / "claim.json"
    path.write_text(json.dumps(data))
    chunks = tmp_path / "empty.json"
    chunks.write_text("[]")
    assert cli.main(["baseline", str(path), "--chunks", str(chunks), "--fake-model"]) == 0
    result = InvestigationResult.model_validate_json(capsys.readouterr().out)
    assert result.triage_outcome == "NEEDS_INFORMATION"
    assert "no policy excerpts in the initial packet" in result.unresolved_issues


def test_build_packet_preserves_supplied_retrieval_provenance():
    claim = ClaimInput.model_validate_json(CLAIM.read_text())
    provenance = {"method": "local-keyword-v1", "source_sha256": "a" * 64}
    packet = build_packet(claim, [], policy_provenance=provenance)
    assert {k: v for k, v in packet.tool_attempts[1].provenance.items() if k != "masking"} == provenance
    assert "masking" not in provenance  # preparation must not mutate caller metadata
    assert packet.tool_attempts[1].provenance["masking"]["version"] == packet.sanitizer_version
    verify_seal(packet)


def test_cli_saved_evidence_and_findings_resolve_after_restart(monkeypatch, tmp_path, capsys):
    from adjudicator.contracts.schemas import Finding
    from adjudicator.storage.db import connect
    from adjudicator.storage.ledger import get_evidence, list_evidence, load_packet, load_result

    configure(monkeypatch, tmp_path)
    original = investigation.run_mode

    def with_finding(*args, **kwargs):
        result = original(*args, **kwargs)
        return result.model_copy(update={"findings": [Finding(
            finding_id="arith-1", category="ARITHMETIC",
            summary="Synthetic invoice mismatch", evidence_ids=["ev_arith"]) ]})

    monkeypatch.setattr(investigation, "run_mode", with_finding)
    assert cli.main(["baseline", str(CLAIM), "--fake-model"]) == 0
    exported = InvestigationResult.model_validate_json(capsys.readouterr().out)
    scope = {"case_id": exported.case_id, "run_id": exported.run_id}
    with closing(connect(tmp_path / "var/adjudicator.sqlite3")) as conn:
        restored = load_result(conn, **scope)
        assert restored == exported
        packet = load_packet(conn, **scope)
        verify_seal(packet)
        entries = list_evidence(conn, **scope)
        assert len(entries) == len(packet.evidence)
        for finding in restored.findings:
            for evidence_id in finding.evidence_ids:
                entry = get_evidence(conn, **scope, evidence_id=evidence_id)
                assert (entry.case_id, entry.run_id) == (exported.case_id, exported.run_id)


def test_database_failure_stops_before_model_dispatch(monkeypatch, tmp_path, capsys):
    configure(monkeypatch, tmp_path)

    def broken_db(*args):
        raise sqlite3.OperationalError("private database path must not be printed")

    def forbidden_client(*args):
        raise AssertionError("database must be ready before model creation")

    monkeypatch.setattr(cli, "connect", broken_db)
    monkeypatch.setattr(cli, "_live_client", forbidden_client)
    assert cli.main(["baseline", str(CLAIM)]) == 2
    error = capsys.readouterr().err
    assert "database" in error.lower() and "private database path" not in error
    assert not (tmp_path / "var/runs").exists()


def test_model_failure_keeps_saved_evidence_and_typed_result(monkeypatch, tmp_path, capsys):
    from adjudicator.llm.client import FakeModelClient, ModelReply
    from adjudicator.storage.db import connect
    from adjudicator.storage.ledger import list_evidence, load_result

    configure(monkeypatch, tmp_path)
    client = FakeModelClient([ModelReply(ok=False, model_id="fake-unavailable", error_kind="UNAVAILABLE", error="HTTP 503")])
    monkeypatch.setattr(cli, "_live_client", lambda s: client)
    assert cli.main(["baseline", str(CLAIM)]) == 0
    result = InvestigationResult.model_validate_json(capsys.readouterr().out)
    with closing(connect(tmp_path / "var/adjudicator.sqlite3")) as conn:
        scope = {"case_id": result.case_id, "run_id": result.run_id}
        assert load_result(conn, **scope).stop_reason == "MODEL_UNAVAILABLE"
        assert list_evidence(conn, **scope)
    assert len(client.calls) == 1


def test_initial_entries_keep_policy_provenance_and_arithmetic_limits():
    from pydantic import TypeAdapter
    from adjudicator.contracts.schemas import PolicyChunk

    chunks = TypeAdapter(list[PolicyChunk]).validate_json((ROOT / "tests/fixtures/policy_chunks_synthetic.json").read_text())
    claim = ClaimInput.model_validate_json(CLAIM.read_text())
    provenance = {"method": "synthetic fixture", "extraction_version": "test-v1", "source_sha256": "a" * 64}
    packet = build_packet(claim, chunks, policy_provenance=provenance)
    assert packet.evidence[0].limitations == packet.arithmetic.limitations
    assert packet.evidence[1].payload["provenance"] == provenance
    verify_seal(EvidencePacket.model_validate_json(packet.model_dump_json()))


def test_cli_initializes_question_records_and_required_checks_before_model(monkeypatch, tmp_path, capsys):
    from adjudicator.storage.checks import list_checks
    from adjudicator.storage.db import connect

    configure(monkeypatch, tmp_path)
    original = investigation.run_mode
    seen = []

    def run(mode, packet, client, **kwargs):
        with closing(connect(tmp_path / "var/adjudicator.sqlite3")) as conn:
            records = list_checks(conn, case_id=kwargs["case_id"], run_id=kwargs["run_id"])
        seen.extend(records)
        assert len(records) == 6
        selections = packet.tool_attempts[1].provenance["selections"]
        assert selections and all("query" in s and "chunk_ids" in s and "excerpts" in s for s in selections)
        assert all("selections" not in e.payload.get("provenance", {}) for e in packet.evidence)
        return original(mode, packet, client, **kwargs)

    monkeypatch.setattr(investigation, "run_mode", run)
    assert cli.main(["baseline", str(CLAIM), "--fake-model"]) == 0
    result = InvestigationResult.model_validate_json(capsys.readouterr().out)
    checks = {r.check.name: r for r in seen}
    assert checks["ARITHMETIC"].check.status == "SATISFIED"  # A completed mismatch is a finding, not an unavailable check.
    assert checks["WEATHER"].check.status == "PENDING"
    for name in ("POLICY_COVERAGE", "POLICY_EXCLUSIONS", "POLICY_DEDUCTIBLE", "POLICY_PERIOD"):
        assert checks[name].check.status == "UNRESOLVED" and checks[name].questions
    assert result.counters.model_calls == 1 and result.counters.tool_attempts == 2 and result.weather is None


def test_retrieval_gap_remains_visible_without_adding_model_calls():
    from pydantic import TypeAdapter
    from adjudicator.contracts.schemas import PolicyChunk, PolicyQuestionResult
    from adjudicator.contracts.enums import WorkflowMode
    from adjudicator.llm.client import FakeModelClient, ModelReply
    from adjudicator.workflows.baseline import run_mode

    ready = ROOT / "tests/fixtures/contracts/ClaimInput__structured_ready.json"
    claim = ClaimInput.model_validate_json(ready.read_text())
    chunks = TypeAdapter(list[PolicyChunk]).validate_json((ROOT / "tests/fixtures/policy_chunks_synthetic.json").read_text())
    gap = PolicyQuestionResult(check_name="POLICY_PERIOD", query="section i policy period",
                               chunk_ids=[], excerpts=[], gap="No matching policy-period passage")
    packet = build_packet(claim, chunks, policy_provenance={"selections": [gap.model_dump(mode="json")]})
    client = FakeModelClient([ModelReply(ok=True, model_id="fake-model", content=cli.FAKE_REPLY)])
    result = run_mode(WorkflowMode.ONE_PASS_BASELINE, packet, client, case_id=claim.case_id, run_id="gap-run")
    assert result.triage_outcome == "NEEDS_INFORMATION"
    assert any("policy-period passage" in issue for issue in result.unresolved_issues)
    assert len(client.calls) == 1


def test_cli_baseline_waits_for_explicit_human_review(monkeypatch, tmp_path, capsys):
    from adjudicator.contracts.schemas import ReviewAction, utcnow
    configure(monkeypatch, tmp_path)
    assert cli.main(['baseline', str(CLAIM), '--chunks', str(ROOT/'tests/fixtures/policy_chunks_synthetic.json'), '--fake-model']) == 0
    result = InvestigationResult.model_validate_json(capsys.readouterr().out)
    assert cli.main(['case-state', '--case-id', result.case_id]) == 0
    case = json.loads(capsys.readouterr().out)
    assert case['execution_state'] == 'AWAITING_REVIEW'
    req = ReviewAction(action_id='cli-human-review', case_id=result.case_id, run_id=result.run_id,
        expected_case_version=case['version'], reviewer_id='synthetic-reviewer',
        decision='ACCEPT_RECOMMENDATION', submitted_at=utcnow())
    path = tmp_path/'review.json'
    path.write_text(req.model_dump_json())
    assert cli.main(['review', str(path)]) == 0
    assert json.loads(capsys.readouterr().out)['execution_state'] == 'COMPLETED'
    assert cli.main(['review', str(path)]) == 0
    assert json.loads(capsys.readouterr().out)['review_history'][-1]['action_id'] == req.action_id
    # Existing cases cannot be silently overwritten by a second baseline invocation.
    assert cli.main(['baseline', str(CLAIM), '--chunks', str(ROOT/'tests/fixtures/policy_chunks_synthetic.json'), '--fake-model']) == 2
    assert 'case already exists' in capsys.readouterr().err

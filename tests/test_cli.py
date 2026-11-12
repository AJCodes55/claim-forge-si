"""The default baseline uses the pinned policy; fixture overrides remain explicit."""

import json
from pathlib import Path

from adjudicator import cli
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
    original = cli.run_mode

    def run(mode, packet, client, **kwargs):
        packets.append(packet)
        return original(mode, packet, client, **kwargs)

    monkeypatch.setattr(cli, "run_mode", run)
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
    assert packet.tool_attempts[1].provenance == provenance
    verify_seal(packet)

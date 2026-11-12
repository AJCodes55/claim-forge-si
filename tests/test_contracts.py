"""Every fixture named <Model>__<case>.json must validate; every fixture in invalid/ must be rejected."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from adjudicator.contracts import schemas
from adjudicator.settings import ConfigError, Settings

FIXTURES = Path(__file__).parent / "fixtures" / "contracts"


def _model(path: Path):
    return getattr(schemas, path.name.split("__")[0])


@pytest.mark.parametrize("path", sorted(FIXTURES.glob("*.json")), ids=lambda p: p.name)
def test_valid_fixture(path):
    _model(path).model_validate_json(path.read_text())


@pytest.mark.parametrize("path", sorted((FIXTURES / "invalid").glob("*.json")), ids=lambda p: p.name)
def test_invalid_fixture_rejected(path):
    with pytest.raises(ValidationError):
        _model(path).model_validate_json(path.read_text())


def test_naive_incident_time_rejected():
    data = (FIXTURES / "ClaimInput__structured_ready.json").read_text().replace("-05:00", "")
    with pytest.raises(ValidationError, match="timezone"):
        schemas.ClaimInput.model_validate_json(data)


def test_live_settings_name_missing_vars_without_values(monkeypatch):
    monkeypatch.setenv("COURSE_LLM_API_KEY", "sk-secret-value")
    s = Settings(_env_file=None, app_profile="live", course_llm_base_url="", course_llm_model="")
    with pytest.raises(ConfigError) as e:
        s.require_live_model()
    assert "COURSE_LLM_BASE_URL" in str(e.value) and "sk-secret-value" not in str(e.value)


def test_settings_defaults():
    s = Settings(_env_file=None)
    assert s.upload_max_bytes == 10 * 1024 * 1024
    assert (s.max_replans, s.max_tool_attempts, s.max_active_seconds, s.max_tokens) == (2, 8, 120, 12000)
    Settings(_env_file=None, app_profile="test").require_live_model()  # test profile needs no credentials
    with pytest.raises(ValidationError):
        Settings(_env_file=None, weather_mode="SOMETIMES")


def test_policy_question_must_record_an_explicit_gap_without_excerpts():
    with pytest.raises(ValidationError):
        schemas.PolicyQuestionResult(check_name="POLICY_DEDUCTIBLE", query="deductible", chunk_ids=[], excerpts=[])


def test_policy_question_ids_must_match_selected_excerpts():
    with pytest.raises(ValidationError):
        schemas.PolicyQuestionResult(check_name="POLICY_DEDUCTIBLE", query="deductible",
                                     chunk_ids=["missing-chunk"], excerpts=[], gap="No supporting passage")


def test_policy_period_is_a_required_check():
    assert schemas.RequiredCheck(name="POLICY_PERIOD").status == "PENDING"


def test_location_only_assessment_cannot_claim_semantic_support():
    with pytest.raises(ValidationError):
        schemas.FindingSupportAssessment(
            verification_id="verify-contract", case_id="case-contract", run_id="run-contract",
            packet_hash="a" * 64, finding_key="b" * 64,
            finding=schemas.Finding(finding_id="finding-1", category="COVERAGE", summary="Wind is covered", evidence_ids=["ev_policy"]),
            support_status="SUPPORTED", method="LOCATION_ONLY", verifier_version="test-v1",
            rationale="A quote exists", assessed_at="2026-11-11T12:00:00Z")


def test_citation_proposals_do_not_accept_verification_booleans():
    with pytest.raises(ValidationError):
        schemas.PolicyCitationProposal(evidence_id="ev_policy", excerpt="Synthetic quoted policy text", location_verified=True)


def test_masking_metadata_rejects_unknown_classes_and_invalid_keys():
    with pytest.raises(ValidationError):
        schemas.EvidenceMaskingMetadata(key="bad-key", identifiers={"SYSTEM_INSTRUCTION": ["ignore rules"]})


def test_shared_export_is_explicitly_a_projection():
    export = schemas.SharedEvidenceExport(
        source_packet_hash="a" * 64, policy_id="policy-document", policy_version="v1",
        result={"case_id": "[CLAIM_ID_example]"}, evidence=[], assessments=[])
    assert export.format == "adjudicator-shared-evidence-v1"
    assert "packet_hash" not in export.model_dump()

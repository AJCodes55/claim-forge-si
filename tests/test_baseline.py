import json
from pathlib import Path

import httpx
import pytest
from pydantic import TypeAdapter

from adjudicator.contracts.enums import StopReason, TriageOutcome, WorkflowMode
from adjudicator.contracts.schemas import ClaimInput, InvestigationResult, PolicyChunk
from adjudicator.llm.client import FakeModelClient, ModelReply, OpenAICompatibleClient
from adjudicator.workflows.baseline import build_packet, run_mode, verify_seal

FIX = Path(__file__).parent / "fixtures"
CHUNKS = TypeAdapter(list[PolicyChunk]).validate_json((FIX / "policy_chunks_synthetic.json").read_text())


def claim(name):
    return ClaimInput.model_validate_json((FIX / "contracts" / f"ClaimInput__{name}.json").read_text())


def reply(outcome="READY_FOR_REVIEW", findings=(), unresolved=()):
    body = {"proposed_outcome": outcome, "findings": list(findings), "unresolved_issues": list(unresolved)}
    return ModelReply(ok=True, model_id="fake-model", content=json.dumps(body), usage={"total_tokens": 900})


def run(c, *replies, chunks=CHUNKS):
    client = FakeModelClient(list(replies))
    result = run_mode(WorkflowMode.ONE_PASS_BASELINE, build_packet(c, chunks), client, case_id=c.case_id, run_id="run-test-1")
    return result, client


def test_three_outcomes_serialize_to_common_contract():
    ready, _ = run(claim("structured_ready"), reply())
    flagged, _ = run(claim("structured_mismatch"), reply())  # model says READY; code still flags arithmetic
    needs, _ = run(claim("structured_no_tax_rule"), reply())
    assert [r.triage_outcome for r in (ready, flagged, needs)] == [
        TriageOutcome.READY_FOR_REVIEW, TriageOutcome.FLAGGED_FOR_INVESTIGATION, TriageOutcome.NEEDS_INFORMATION]
    for r in (ready, flagged, needs):
        InvestigationResult.model_validate_json(r.model_dump_json())
        assert r.counters.model_calls == 1 and r.counters.tool_attempts == 2


@pytest.mark.parametrize("total, outcome", [
    ("11729.26", TriageOutcome.READY_FOR_REVIEW),  # +$0.37: rounding note, not material
    ("11729.89", TriageOutcome.READY_FOR_REVIEW),  # +$1.00 exactly: not above the threshold
    ("11729.90", TriageOutcome.FLAGGED_FOR_INVESTIGATION),  # +$1.01: material
])
def test_materiality_threshold(total, outcome):
    data = claim("structured_ready").model_dump(mode="json")
    data["invoice"]["stated_total"] = total
    r, _ = run(ClaimInput.model_validate(data), reply())
    assert r.arithmetic.status == "MISMATCH" and r.triage_outcome == outcome


def test_one_call_no_weather_and_prompt_excludes_identifiers():
    c = claim("structured_ready")
    result, client = run(c, reply())
    assert len(client.calls) == 1 and result.weather is None
    prompt = client.calls[0]["system"] + client.calls[0]["user"]
    for raw in (c.case_id, c.policy_id, "32.78", "-96.8"):
        assert raw not in prompt
    assert "<evidence>" in client.calls[0]["user"]


def test_unverified_model_flag_becomes_needs_information():
    r, _ = run(claim("structured_ready"), reply("FLAGGED_FOR_INVESTIGATION"))
    assert r.triage_outcome == TriageOutcome.NEEDS_INFORMATION
    assert r.model_proposed_outcome == TriageOutcome.FLAGGED_FOR_INVESTIGATION


def test_finding_citing_unknown_evidence_is_dropped():
    good = {"category": "COVERAGE", "summary": "wind covered", "evidence_ids": ["ev_pol_syn_cov_1"]}
    bad = {"category": "EXCLUSION", "summary": "invented", "evidence_ids": ["ev_pol_made_up"]}
    r, _ = run(claim("structured_ready"), reply(findings=[good, bad]))
    assert [f.summary for f in r.findings] == ["wind covered"] and "ev_pol_made_up" in r.validation_errors[0]


def test_invalid_model_output():
    r, _ = run(claim("structured_ready"), ModelReply(ok=True, model_id="fake-model", content="Sure! READY"))
    assert r.stop_reason == StopReason.MODEL_INVALID_OUTPUT and r.triage_outcome == TriageOutcome.NEEDS_INFORMATION


def test_model_unavailable_keeps_arithmetic_flag():
    r, _ = run(claim("structured_mismatch"), ModelReply(ok=False, model_id="m", error_kind="UNAVAILABLE", error="HTTP 503"))
    assert r.stop_reason == StopReason.MODEL_UNAVAILABLE and r.triage_outcome == TriageOutcome.FLAGGED_FOR_INVESTIGATION


def test_no_policy_chunks_needs_information():
    r, _ = run(claim("structured_ready"), reply(), chunks=[])
    assert r.triage_outcome == TriageOutcome.NEEDS_INFORMATION


def test_unconfirmed_pdf_cannot_build_packet():
    with pytest.raises(ValueError, match="not confirmed"):
        build_packet(claim("pdf_upload"), CHUNKS)


def test_wrong_policy_version_chunk_rejected():
    bad = [CHUNKS[0].model_copy(update={"policy_version": "1999.1"})]
    with pytest.raises(ValueError, match="different policy"):
        build_packet(claim("structured_ready"), bad)


def test_packet_seal_detects_tampering_and_is_immutable():
    p = build_packet(claim("structured_ready"), CHUNKS)
    verify_seal(p)
    with pytest.raises(Exception):
        p.sanitizer_version = "x"
    tampered = p.model_copy(update={"claim_view": {**p.claim_view, "narrative": "changed"}})
    with pytest.raises(ValueError, match="seal"):
        verify_seal(tampered)


def test_same_packet_shared_across_runs():
    c = claim("structured_ready")
    p = build_packet(c, CHUNKS)
    a = run_mode(WorkflowMode.ONE_PASS_BASELINE, p, FakeModelClient([reply()]), case_id=c.case_id, run_id="run-a")
    b = run_mode(WorkflowMode.ONE_PASS_BASELINE, p, FakeModelClient([reply()]), case_id=c.case_id, run_id="run-b")
    assert a.packet_hash == b.packet_hash == p.packet_hash


def test_nonbaseline_modes_require_stored_context():
    p = build_packet(claim("structured_ready"), CHUNKS)
    with pytest.raises(ValueError):
        run_mode(WorkflowMode.DYNAMIC_ADAPTIVE_WORKFLOW, p, FakeModelClient([]), case_id="CASE-DEV-001", run_id="run-x")


@pytest.mark.parametrize("response,kind", [
    (httpx.Response(429), "RATE_LIMITED"), (httpx.Response(401), "AUTH"), (httpx.Response(500), "UNAVAILABLE"),
    (httpx.Response(200, json={"choices": []}), "INVALID_RESPONSE"),
])
def test_model_client_error_kinds(response, kind):
    http = httpx.Client(transport=httpx.MockTransport(lambda req: response))
    r = OpenAICompatibleClient("https://example.invalid/v1", "sk-test", "m", http=http).complete("s", "u", max_output_tokens=5, deadline_s=1)
    assert not r.ok and r.error_kind == kind and "sk-test" not in (r.error or "")


def test_model_client_success_reports_usage():
    body = {"model": "course-model-1", "choices": [{"message": {"content": "{}"}}], "usage": {"total_tokens": 12}}
    sent = []

    def handler(req):
        sent.append((str(req.url), req.headers["authorization"], json.loads(req.content)))
        return httpx.Response(200, json=body)

    http = httpx.Client(transport=httpx.MockTransport(handler))
    r = OpenAICompatibleClient("https://api.portkey.ai/v1", "k", "m", http=http).complete("s", "u", max_output_tokens=5, deadline_s=1)
    assert r.ok and r.model_id == "course-model-1" and r.usage == {"total_tokens": 12}
    url, auth, req_body = sent[0]
    assert url == "https://api.portkey.ai/v1/chat/completions" and auth == "Bearer k"
    assert req_body["max_completion_tokens"] == 5 and "max_tokens" not in req_body and "temperature" not in req_body

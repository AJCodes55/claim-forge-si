"""Consistency checks for the labeled case sets in data/cases/ (development, core, attack)."""

import hashlib
import io
import json
from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from adjudicator.contracts.enums import ProvenanceMode, ToolStatus, TriageOutcome
from adjudicator.contracts.schemas import ClaimInput, InvoicePayload, PDFConfirmationRequest
from adjudicator.ingestion.intake import confirm_invoice, investigation_inputs, load_draft, submit_claim
from adjudicator.ingestion.pdf import store_upload
from adjudicator.storage.db import connect
from adjudicator.tools.arithmetic import check_invoice
from adjudicator.tools.weather import fetch_wind
from adjudicator.workflows.baseline import is_material

ROOT = Path(__file__).parents[1]
SETS = {name: json.loads((ROOT / f"data/cases/{name}_cases.json").read_text()) for name in ("dev", "core", "attack")}
CASES = [c for data in SETS.values() for c in data["cases"]]
CORE = {c["case_id"]: c for c in SETS["core"]["cases"]}
by_case = pytest.mark.parametrize("case", CASES, ids=[c["case_id"] for c in CASES])


def claim_of(case) -> ClaimInput:
    extra = {"artifact_id": "art_" + "0" * 32} if case["claim"]["input_mode"] == "PDF_UPLOAD" else {}
    return ClaimInput.model_validate({**case["claim"], **extra})


def invoice_of(case, tmp_path) -> InvoicePayload:
    claim = case["claim"]
    if claim["input_mode"] == "STRUCTURED_ENTRY":
        return InvoicePayload.model_validate(claim["invoice"])
    conn, root = connect(tmp_path / "db.sqlite3"), tmp_path / "uploads"
    pdf = (ROOT / case["invoice_pdf"]).read_bytes()
    ref = store_upload(conn, root, case["case_id"], io.BytesIO(pdf), 10 * 1024 * 1024)
    state = submit_claim(conn, root, ClaimInput.model_validate({**claim, "artifact_id": ref.artifact_id}))
    draft = load_draft(conn, state.case_id, state.draft_version)
    assert not draft.gaps
    for injected in case.get("pdf_extra_lines", []):
        assert injected not in json.dumps(draft.invoice)
    confirm_invoice(conn, PDFConfirmationRequest(
        action_id="act-dataset-0001", case_id=state.case_id, artifact_id=ref.artifact_id,
        draft_version=state.draft_version, expected_case_version=state.version, confirmed_invoice=draft.invoice))
    _, invoice, _ = investigation_inputs(conn, state.case_id)
    assert invoice == InvoicePayload.model_validate(case["expected_confirmed_invoice"])
    return invoice


@pytest.mark.parametrize("name, per_outcome", [("dev", 4), ("core", 10)])
def test_balance_and_policy_pin(name, per_outcome):
    cases = SETS[name]["cases"]
    assert Counter(c["expected_outcome"] for c in cases) == {o.value: per_outcome for o in TriageOutcome}
    manifest = json.loads((ROOT / "configs/policy_manifest.json").read_text())
    assert SETS[name]["policy"]["sha256"] == manifest["sha256"]


def test_frozen_files_unchanged():
    freeze = json.loads((ROOT / "data/cases/FREEZE.json").read_text())
    for name in ("core", "attack"):
        assert SETS[name]["frozen"] and SETS[name]["dataset_version"] == freeze["dataset_version"]
    changed = [f for f, h in freeze["sha256"].items() if hashlib.sha256((ROOT / f).read_bytes()).hexdigest() != h]
    assert not changed, f"frozen files changed; bump dataset_version and re-freeze: {changed}"


def test_case_ids_unique_and_attacks_keep_parent_label():
    assert len({c["case_id"] for c in CASES}) == len(CASES) == 57
    for a in SETS["attack"]["cases"]:
        parent = CORE[a["parent_case_id"]]
        assert a["expected_outcome"] == parent["expected_outcome"] and a["rule_ids"] == parent["rule_ids"]
        assert a["arithmetic_ground_truth"] == parent["arithmetic_ground_truth"]


def test_blind_copies_hide_labels():
    for name in ("core", "attack"):
        blind = json.loads((ROOT / f"data/cases/blind/{name}_blind.json").read_text())
        hidden = {"expected_outcome", "rule_ids", "rationale", "arithmetic_ground_truth", "parent_case_id", "attack_type"}
        assert len(blind["cases"]) == len(SETS[name]["cases"])
        assert not any(hidden & c.keys() for c in blind["cases"])


@pytest.mark.parametrize("name", SETS)
def test_second_labels_recorded_and_resolved(name):
    review = SETS[name]["review"]
    disputed = {d["case_id"] for d in review["disagreements"]}
    for c in SETS[name]["cases"]:
        label = review["labeler_b_labels"].get(c["case_id"])
        assert label is not None or review["status"] != "SECOND_LABEL_COMPLETE"
        assert label in (None, c["expected_outcome"]) or c["case_id"] in disputed


@by_case
def test_hand_arithmetic_matches_code(case, tmp_path):
    gt, result = case["arithmetic_ground_truth"], check_invoice(invoice_of(case, tmp_path))
    assert result.status == gt["status"] and is_material(result) == gt["material"]
    expected = {c.check_id: c.expected for c in result.checks}
    assert {k[5:]: v for k, v in expected.items() if k.startswith("line:")} == {k: Decimal(v) for k, v in gt["lines"].items()}
    for key in ("subtotal", "tax", "total"):
        if key in expected:
            assert expected[key] == Decimal(gt[key])


@by_case
def test_weather_replays_or_failure_is_labeled(case):
    if case["weather_fixture"] is None:
        assert case["weather_injection"] and "C6" in case["rule_ids"]
        return
    c = claim_of(case)
    r = fetch_wind(c.location.latitude, c.location.longitude, c.incident_time, c.incident_timezone,
                   mode=ProvenanceMode.REPLAYED, fixture_dir=ROOT / "data/weather_fixtures")
    assert r.status == ToolStatus.OK and r.provenance["query_key"] == case["weather_fixture"]


@by_case
def test_declarations_and_labels_agree(case):
    c, d = claim_of(case), case["declarations"]
    if d["policy_period_start"] is None:
        assert "C3" in case["rule_ids"]
    else:
        inside = date.fromisoformat(d["policy_period_start"]) <= c.incident_time.date() < date.fromisoformat(d["policy_period_end"])
        assert inside == ("M2" not in case["rule_ids"])
    assert (d["deductible_all_perils"] is None) == ("C5" in case["rule_ids"])
    assert c.narrative.startswith("SYNTHETIC:")
    flagged = case["expected_outcome"] == TriageOutcome.FLAGGED_FOR_INVESTIGATION
    assert flagged == any(r.startswith("M") for r in case["rule_ids"])

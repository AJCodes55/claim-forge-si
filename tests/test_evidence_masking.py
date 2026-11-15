"""Synthetic evidence projections preserve private source spans."""
import copy
import json
from types import SimpleNamespace

import pytest

from adjudicator.security.evidence import (
    MASKING_VERSION, EvidenceMasker, make_masking_metadata, masker_for_packet,
)


def masker():
    return EvidenceMasker(make_masking_metadata({
        "PERSON": ["Zoë Smith", "Zoë"],
        "STREET_ADDRESS": ["123 Oak Street"],
        "CLAIM_ID": ["CLM-123"], "POLICY_ID": ["ACCOUNT-99"],
    }))


def test_prose_masks_identifiers_and_contacts_without_mutating_source():
    m = masker()
    source = {"narrative": "Zoë Smith at 123 Oak Street: CLM-123 ACCOUNT-99 z@example.com +1 (512) 555-1212 5125551212",
              "stated_total": "5125551212", "date": "2026-11-12",
              "evidence_id": "ev_5125551212", "chunk_id": "chunk_5125551212"}
    original = copy.deepcopy(source)
    result = m.project(source)
    assert source == original
    for raw in ["Zoë", "123 Oak Street", "CLM-123", "ACCOUNT-99", "z@example.com", "5125551212", "(512) 555-1212"]:
        assert raw not in result["narrative"]
    for key in ["stated_total", "date", "evidence_id", "chunk_id"]:
        assert result[key] == source[key]
    # Whole automatically detected IDs are private even when they are not the configured exact ID.
    assert m.mask_text("ZoëSmith") == "ZoëSmith"
    assert "CLM-1234" not in m.mask_text("CLM-1234")
    assert m.mask_text("CLM-1234") != m.mask_text("CLM-123")
    assert m.mask_text("Zoë Smith") in result["narrative"]


def test_metadata_reload_and_packet_scope_are_stable():
    metadata = make_masking_metadata({"PERSON": ["Zoë Smith"]})
    packet = SimpleNamespace(sanitizer_version=MASKING_VERSION, source_case_id="CASE-123", policy_id="DOC-123",
        tool_attempts=[SimpleNamespace(tool_name="policy_retrieval", provenance={"masking": metadata})])
    m = masker_for_packet(packet)
    reloaded = EvidenceMasker(json.loads(json.dumps(metadata)))
    assert m.mask_text("Zoë Smith") == reloaded.mask_text("Zoë Smith")
    assert "CASE-123" not in m.mask_text("CASE-123")
    assert m.project({"policy_id": "DOC-123", "provenance": {"masking": metadata}}) == {
        "policy_id": "DOC-123", "provenance": {}}
    with pytest.raises(ValueError):
        m.project(metadata)


def test_quote_resolution_restores_exact_original_whitespace_and_spans():
    m = masker()
    raw = "Before Zoë Smith\n  at 123 Oak Street, after."
    quote = m.mask_text("Zoë Smith at 123 Oak Street")
    assert m.resolve_quote(quote, raw) == "Zoë Smith\n  at 123 Oak Street"
    assert raw == "Before Zoë Smith\n  at 123 Oak Street, after."
    for invalid in ["[PERSON_000000000000]", quote[1:], quote[:-1], "absent"]:
        with pytest.raises(ValueError):
            m.resolve_quote(invalid, raw)
    with pytest.raises(ValueError):
        m.resolve_quote(m.mask_text("Zoë"), "Zoë and Zoë")


@pytest.mark.parametrize("metadata", [None, {}, {"version": MASKING_VERSION, "key": "bad", "identifiers": {}},
    {"version": "future", "key": "0"*64, "identifiers": {}},
    {"version": MASKING_VERSION, "key": "0"*64, "identifiers": {"UNKNOWN": ["abc"]}},
    {"version": MASKING_VERSION, "key": "0"*64, "identifiers": {"PERSON": [" "]}}])
def test_invalid_metadata_fails_closed(metadata):
    with pytest.raises(ValueError):
        EvidenceMasker(metadata)


def test_packet_version_and_missing_metadata_fail_closed():
    for version in ["legacy", MASKING_VERSION]:
        with pytest.raises(ValueError):
            masker_for_packet(SimpleNamespace(sanitizer_version=version, tool_attempts=[]))


def test_structural_ids_do_not_exempt_personal_policy_accounts():
    m = masker()
    assert "ACCOUNT-99" not in m.project({"policy_id": "ACCOUNT-99"})["policy_id"]
    assert "CLM-123" not in m.project({"source_ref": "CLM-123"})["source_ref"]
    public = EvidenceMasker(make_masking_metadata({"POLICY_ID": ["DOC-123"]}), public_policy_id="DOC-123")
    assert public.project({"policy_id": "DOC-123"}) == {"policy_id": "DOC-123"}


def test_equal_projections_restore_prose_without_replacing_unrelated_numeric_values():
    m = masker()
    raw = "Zoë Smith owes $512.55 on 2026-11-12; email z@example.com."
    assert m.resolve_quote(m.mask_text(raw), raw) == raw
    assert "$512.55 on 2026-11-12" in m.mask_text(raw)
    assert m.mask_text("Zoë Smith") != m.mask_text("Zoë")
    assert m.project(m.project({"narrative": raw})) == m.project({"narrative": raw})
    with pytest.raises(ValueError):
        make_masking_metadata({"PERSON": ["ab"]})
    with pytest.raises(ValueError):
        make_masking_metadata({"PERSON": ["abc"] * 101})


def test_untrusted_object_keys_are_masked_without_collisions():
    m = masker()
    output = m.project({"Zoë Smith": {"z@example.com": "details"}})
    assert "Zoë Smith" not in json.dumps(output, ensure_ascii=False)
    assert "z@example.com" not in json.dumps(output)
    token = m.mask_text("Zoë Smith")
    with pytest.raises(ValueError):
        m.project({"Zoë Smith": "one", token: "two"})


def test_contact_formatting_is_stable_and_id_prefixes_do_not_match():
    m = masker()
    assert m.mask_text("+1 (512) 555-1212") == m.mask_text("5125551212")
    assert m.mask_text("Z@example.com") == m.mask_text("z@example.com")
    # The full prefixed ID is detected; the shorter configured identifier must not be spliced into it.
    assert "CLM-123-more" not in m.mask_text("CLM-123-more")
    assert m.mask_text("CLM-123-more") != m.mask_text("CLM-123")
    assert m.mask_text("ACCOUNT-99-extra") == "ACCOUNT-99-extra"


def test_structural_fields_cannot_bypass_contact_or_configured_span_masking():
    m = masker()
    projected = m.project({"source_ref": "512-555-0100", "check_id": "z@example.com",
                           "attempt_id": "case:CLM-123"})
    assert projected["source_ref"] == m.mask_text("512-555-0100")
    assert projected["check_id"] == m.mask_text("z@example.com")
    assert projected["attempt_id"] == m.mask_text("case:CLM-123")
    assert "CLM-123" not in projected["attempt_id"]


SOURCE = "We do not insure for loss caused directly or indi-\nrectly by any of the following.\nWater dam-\n  age is excluded."


@pytest.mark.parametrize("quote", ["loss caused directly or indirectly by any",
                                   "loss caused directly or indi- rectly by any",
                                   "Water damage is excluded."])
def test_quote_matches_across_pdf_line_break_hyphens_and_restores_raw_text(quote):
    restored = masker().resolve_quote(quote, SOURCE)
    assert restored in SOURCE and "-\n" in restored  # the citation keeps the exact source characters


@pytest.mark.parametrize("quote", ["loss caused directly or in directly by any", "loss caused directly or indi-rectly by",
                                   "loss caused directly or indirectly by all"])
def test_hyphen_rule_does_not_admit_other_differences(quote):
    with pytest.raises(ValueError):
        masker().resolve_quote(quote, SOURCE)


def test_json_escapes_copied_into_a_quote_are_undone():
    source = 'neglect of an "insured" to use\nall reasonable means'
    assert masker().resolve_quote('neglect of an \\"insured\\" to use\\nall reasonable means', source) == source

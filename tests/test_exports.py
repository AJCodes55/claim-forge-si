"""Shared views preserve source references without exporting private runtime data."""
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from adjudicator.contracts.schemas import ClaimInput, Finding, FindingSupportAssessment, PolicyChunk
from adjudicator.llm.client import FakeModelClient, ModelReply
from adjudicator.storage.assessments import save_assessment
from adjudicator.storage.db import connect
from adjudicator.storage.exports import export_evidence
from adjudicator.storage.ledger import LedgerNotFound, append_evidence, create_run, load_packet, save_result
from adjudicator.verification.policy import finding_key
from adjudicator.workflows.baseline import _hash, build_packet, run_baseline

FIXTURES = Path(__file__).parent / 'fixtures'
SCOPE = dict(case_id='CASE-EXPORT-SECRET', run_id='run-export')
PRIVATE = 'Synthetic Avery Owner'


@pytest.fixture
def stored(tmp_path):
    claim = ClaimInput.model_validate_json((FIXTURES / 'contracts/ClaimInput__structured_ready.json').read_text())
    chunks = TypeAdapter(list[PolicyChunk]).validate_json((FIXTURES / 'policy_chunks_synthetic.json').read_text())
    packet = build_packet(claim, chunks, masking_identifiers={'PERSON': [PRIVATE]})
    path = tmp_path / 'export.sqlite3'
    conn = connect(path)
    create_run(conn, packet, **SCOPE)
    reply = ModelReply(ok=True, model_id='fake', content=json.dumps({
        'proposed_outcome': 'READY_FOR_REVIEW', 'findings': [{
            'category': 'ARITHMETIC', 'summary': f'{PRIVATE} paid; contact avery@example.test or 512-555-0123',
            'evidence_ids': ['ev_arith']}], 'unresolved_issues': []}))
    result = save_result(conn, run_baseline(packet, FakeModelClient([reply]), **SCOPE))
    entry = packet.evidence[0].model_copy(update={
        **SCOPE, 'evidence_id': 'ev_export_extra', 'kind': 'WEATHER_CONTEXT',
        'payload': {'data': {'gust': 32, 'note': PRIVATE}, 'provenance': {
            'location': {'latitude': 32.78, 'longitude': -96.8},
            'requested_location': [32.78, -96.8], 'requested_location_rounded': [32.78, -96.80], 'grid_cell': 'private-grid',
            'masking': {'key': 'private-key'}, 'nested': {'coordinates': [1, 2], 'note': PRIVATE}}}})
    append_evidence(conn, entry)
    finding = Finding(finding_id='audit', category='INFO_GAP', summary=PRIVATE, evidence_ids=['ev_arith'])
    save_assessment(conn, FindingSupportAssessment(
        verification_id='verify-export', **SCOPE, packet_hash=packet.packet_hash,
        finding_key=finding_key(finding), finding=finding, support_status='UNKNOWN',
        method='LOCATION_ONLY', verifier_version='test-v1', rationale=f'Contact {PRIVATE}',
        assessed_at=datetime.now(UTC)))
    return conn, path, packet, result


def test_shared_export_masks_all_views_and_omits_private_metadata(stored):
    conn, _, packet, result = stored
    exported = export_evidence(conn, **SCOPE)
    text = json.dumps(exported)
    assert exported['format'] == 'adjudicator-shared-evidence-v1'
    assert exported['masking_version'] == packet.sanitizer_version
    assert exported['source_packet_hash'] == packet.packet_hash
    assert exported['policy_id'] == packet.policy_id
    assert exported['policy_version'] == packet.policy_version
    assert exported['extraction_version'] is None
    for secret in (PRIVATE, packet.source_case_id, 'avery@example.test', '512-555-0123', SCOPE['case_id'], 'private-key', 'private-grid'):
        assert secret not in text
    for key in ('"packet_hash"', '"finding_key"', '"masking"', '"identifiers"', '"key"',
                '"requested_location_rounded"', '"location"', '"latitude"', '"longitude"', '"coordinates"', '"requested_location"', '"grid_cell"'):
        assert key not in text
    assert exported['result']['arithmetic'] == result.arithmetic.model_dump(mode='json')
    policy = next(e for e in exported['evidence'] if e['kind'] == 'POLICY_EXCERPT')
    original = next(e for e in packet.evidence if e.evidence_id == policy['evidence_id'])
    for field in ('chunk_id', 'page_number', 'section'):
        assert policy['payload'][field] == original.payload[field]
    assert exported['assessments'][0]['finding']['summary'] in exported['assessments'][0]['rationale']
    private_key = next(a.provenance['masking']['key'] for a in packet.tool_attempts if a.tool_name == 'policy_retrieval')
    assert private_key not in text
    assert exported['limitations']


def test_export_is_stable_after_reload_and_never_changes_private_storage(stored):
    conn, path, packet, _ = stored
    before = conn.iterdump()
    snapshot = tuple(before)
    first = export_evidence(conn, **SCOPE)
    assert tuple(conn.iterdump()) == snapshot
    assert load_packet(conn, **SCOPE).model_dump_json() == packet.model_dump_json()
    conn.close()
    restarted = connect(path)
    assert export_evidence(restarted, **SCOPE) == first
    assert tuple(restarted.iterdump()) == snapshot


@pytest.mark.parametrize('scope', [dict(case_id='wrong', run_id='run-export'),
                                  dict(case_id='CASE-EXPORT-SECRET', run_id='wrong')])
def test_shared_export_rejects_wrong_scope(stored, scope):
    with pytest.raises(LedgerNotFound):
        export_evidence(stored[0], **scope)


def test_legacy_packet_is_privately_readable_but_cannot_be_shared(stored):
    conn, _, packet, _ = stored
    changed = packet.model_copy(update={'sanitizer_version': 'legacy-unmasked'})
    changed = changed.model_copy(update={'packet_hash': _hash(changed)})
    other = dict(case_id='CASE-LEGACY', run_id='run-legacy')
    create_run(conn, changed, **other)
    assert load_packet(conn, **other) == changed
    with pytest.raises(ValueError, match='(?i)mask|version'):
        export_evidence(conn, **other)


@pytest.mark.parametrize('version', ['policy-text-v1', 'policy avery@example.test'])
def test_recorded_extraction_version_is_kept_as_lineage(stored, version):
    conn, _, packet, result = stored
    attempts = [attempt.model_copy(update={'provenance': {**attempt.provenance, 'extraction_version': version}})
                if attempt.tool_name == 'policy_retrieval' else attempt for attempt in packet.tool_attempts]
    versioned = packet.model_copy(update={'tool_attempts': attempts})
    versioned = versioned.model_copy(update={'packet_hash': _hash(versioned)})
    scope = dict(case_id='CASE-VERSIONED', run_id='run-versioned')
    create_run(conn, versioned, **scope)
    save_result(conn, result.model_copy(update={**scope, 'packet_hash': versioned.packet_hash}))
    exported_version = export_evidence(conn, **scope)['extraction_version']
    if version == 'policy-text-v1':
        assert exported_version == version
    else:
        assert 'avery@example.test' not in exported_version
        assert exported_version.startswith('policy [EMAIL_')


def _with_policy_identity(conn, packet, result, *, policy_id, policy_version):
    chunks = [chunk.model_copy(update={'policy_id': policy_id, 'policy_version': policy_version})
              for chunk in packet.policy_chunks]
    entries = [entry.model_copy(update={'source_ref': f'{policy_id}@{policy_version}#p{entry.payload["page_number"]}'})
               if entry.kind == 'POLICY_EXCERPT' else entry for entry in packet.evidence]
    changed = packet.model_copy(update={'policy_id': policy_id, 'policy_version': policy_version,
                                        'policy_chunks': chunks, 'evidence': entries})
    changed = changed.model_copy(update={'packet_hash': _hash(changed)})
    scope = dict(case_id='CASE-IDENTITY', run_id='run-identity')
    create_run(conn, changed, **scope)
    save_result(conn, result.model_copy(update={**scope, 'packet_hash': changed.packet_hash}))
    return scope


@pytest.mark.parametrize('version', ['owner@example.test', '512-555-0123', PRIVATE])
def test_policy_version_is_masked_even_at_export_root(stored, version):
    conn, _, packet, result = stored
    scope = _with_policy_identity(conn, packet, result, policy_id=packet.policy_id, policy_version=version)
    exported = export_evidence(conn, **scope)
    assert version not in json.dumps(exported)
    assert exported['policy_version'].startswith('[')


def test_personal_looking_document_identity_cannot_escape_through_export_root(stored):
    conn, _, packet, result = stored
    scope = _with_policy_identity(conn, packet, result, policy_id='512-555-0123', policy_version=packet.policy_version)
    with pytest.raises(ValueError):
        export_evidence(conn, **scope)

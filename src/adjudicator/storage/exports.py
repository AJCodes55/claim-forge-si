"""Explicit shared projections; canonical packets and results stay private in SQLite."""
import sqlite3

from adjudicator.contracts.schemas import SharedEvidenceExport
from adjudicator.security.evidence import masker_for_packet, masker_for_view
from adjudicator.storage.decisions import list_decisions
from adjudicator.storage.assessments import list_assessments
from adjudicator.storage.ledger import list_evidence, load_packet, load_result

# Shared exports omit private configuration and precise weather-request locations at any depth.
_PRIVATE_KEYS = frozenset({
    'masking', 'identifiers', 'key', 'packet_hash', 'finding_key', 'fact_context_hash', 'location',
    'latitude', 'longitude', 'lat', 'lon', 'lng', 'coordinates', 'grid_cell',
    'requested_location', 'requested_location_rounded', 'resolved_location',
})


def _public(value):
    """Strip private runtime fields before the scoped masker sees the export view."""
    if isinstance(value, dict):
        return {key: _public(item) for key, item in value.items() if key.lower() not in _PRIVATE_KEYS}
    if isinstance(value, list):
        return [_public(item) for item in value]
    return value


def export_evidence(conn: sqlite3.Connection, *, case_id: str, run_id: str) -> dict:
    """Read one validated run and return a masked, noncanonical sharing envelope."""
    scope = dict(case_id=case_id, run_id=run_id)
    packet = load_packet(conn, **scope)
    # Validate masking first: legacy private packets must never fall back to raw shared output.
    masker = masker_for_packet(packet, extra_identifiers={'CLAIM_ID': [case_id]})
    result = load_result(conn, **scope)
    evidence = list_evidence(conn, **scope)
    assessments = list_assessments(conn, **scope)
    extraction_version = next((attempt.provenance.get('extraction_version')
                               for attempt in packet.tool_attempts
                               if attempt.tool_name == 'policy_retrieval'), None)
    raw_view = _public({
        'result': result.model_dump(mode='json'),
        'evidence': [entry.model_dump(mode='json') for entry in evidence],
        'assessments': [assessment.model_dump(mode='json') for assessment in assessments],
        'decisions': [d.model_dump(mode='json') for d in list_decisions(conn, **scope)],
    })
    from adjudicator.storage.continuations import continuation_for_run
    continuation = continuation_for_run(conn, case_id, run_id)
    if continuation is not None:
        before = continuation.approved_budget.counters
        after = result.counters
        raw_view['lineage'] = {
            'parent_run_id': continuation.parent_run_id,
            'review_action_id': continuation.review_action_id,
            'kind': 'HUMAN_AUTHORIZED_CONTINUATION',
            'counters_are_cumulative': True,
            'run_local_counters': {name: (getattr(after, name) - getattr(before, name)
                if getattr(after, name) is not None and getattr(before, name) is not None else None)
                for name in ('model_calls', 'tool_attempts', 'replans', 'tokens_used', 'tokens_reserved', 'active_ms')},
        }
    masker = masker_for_view(packet, raw_view, extra_identifiers={'CLAIM_ID': [case_id]})
    view = masker.project(raw_view)
    # This hash identifies the private source packet; it does not authenticate the transformed view.
    envelope = SharedEvidenceExport(
        format='adjudicator-shared-evidence-v1', masking_version=packet.sanitizer_version,
        extraction_version=masker.mask_text(extraction_version) if isinstance(extraction_version, str) else extraction_version,
        source_packet_hash=packet.packet_hash,
        policy_id=masker.mask_text(packet.policy_id), policy_version=masker.mask_text(packet.policy_version), **view,
        limitations=[
            'Synthetic inputs only: contextual PII detection and configured identifiers are masked; '
            'bare names, nonstandard addresses and unsupported languages may be missed.',
            'Source packet hash is private-source lineage, not a seal of this transformed export.',
            'Policy source excerpts remain private educational material; this export does not authorize publication.',
        ],
    )
    shared = envelope.model_dump(mode='json')
    if continuation is None:
        shared.pop('lineage', None)
    return shared

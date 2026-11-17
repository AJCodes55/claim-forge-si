"""Process-local sealed shared preparation for isolated comparison runs.

The receipt is minted by trusted preparation, never accepted from HTTP or model
text. Its process-local MAC detects changed receipt fields; durable per-run
recovery still uses the existing execution journal, not a replay of this receipt.
"""
from dataclasses import dataclass, field
import hashlib
import hmac
import json
import math
import os
import secrets
import time

from adjudicator.contracts.schemas import EvidencePacket
from adjudicator.ingestion.errors import Conflict
from adjudicator.ingestion.intake import investigation_inputs, load_case, load_declarations, load_draft
from adjudicator.security.evidence import masker_for_packet
from adjudicator.workflows.baseline import verify_seal

_KEY=secrets.token_bytes(32)

@dataclass(frozen=True)
class PreparedInvestigation:
    packet_json: str = field(repr=False)
    input_hash: str
    policy_hash: str
    active_ms: int
    signature: str = field(repr=False)


def _digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def inputs(conn,case_id):
    """Read only confirmed intake; preserve exact invoice/declaration/security facts."""
    claim,invoice,version=investigation_inputs(conn,case_id)
    case=load_case(conn,case_id)
    declarations=load_declarations(conn,case_id)
    draft=load_draft(conn,case_id,case.draft_version) if case.draft_version is not None else None
    signals=(draft.security_signals if draft and draft.extractor_version=='layout-v2-injection-screen'
        else ['injection-screen-v1:UNSCREENED_PDF:root'] if draft else [])
    value={'claim':claim.model_dump(mode='json'),'invoice':invoice.model_dump(mode='json'),'invoice_version':version,
        'case_version':case.version,'declarations':declarations.model_dump(mode='json') if declarations else None,
        'ingestion_security_signals':signals}
    return claim,invoice,version,declarations,signals,_digest(value)


def policy_hash(index,chunks):
    if index is not None and chunks is not None:raise ValueError('choose index or chunks')
    if index is None:
        if chunks is None:raise ValueError('index or chunks is required')
        return _digest({'fixture_chunks':[c.model_dump(mode='json') for c in chunks]})
    return _digest({'policy_id':index.policy_id,'policy_version':index.policy_version,'provenance':index.provenance,
        'chunks':[c.model_dump(mode='json') for c in index.chunks]})


def _signature(packet_json,input_hash,policy_hash,active_ms):
    body=json.dumps([packet_json,input_hash,policy_hash,active_ms,os.getpid()],separators=(',',':')).encode()
    return hmac.new(_KEY,body,hashlib.sha256).hexdigest()


def prepare_investigation(conn,*,case_id,expected_case_version,index=None,chunks=None):
    from adjudicator.workflows.investigation import _packet
    started=time.monotonic()
    case=load_case(conn,case_id)
    if case.version!=expected_case_version:raise Conflict('stale shared preparation case version')
    claim,invoice,_,declarations,signals,binding=inputs(conn,case_id)
    policy=policy_hash(index,chunks)
    packet=_packet(claim,invoice,index,chunks,declarations,signals)
    masker_for_packet(packet)
    if inputs(conn,case_id)[-1]!=binding or policy_hash(index,chunks)!=policy:
        raise Conflict('source changed during shared preparation')
    active_ms=math.ceil((time.monotonic()-started)*1000)
    packet_json=packet.model_dump_json()
    return PreparedInvestigation(packet_json,binding,policy,active_ms,_signature(packet_json,binding,policy,active_ms))


def validate_preparation(prepared,conn,*,case_id,index=None,chunks=None):
    if not isinstance(prepared,PreparedInvestigation) or not isinstance(prepared.signature,str) or not hmac.compare_digest(prepared.signature,
            _signature(prepared.packet_json,prepared.input_hash,prepared.policy_hash,prepared.active_ms)):
        raise Conflict('shared preparation receipt is invalid or belongs to another process')
    if prepared.input_hash!=inputs(conn,case_id)[-1] or prepared.policy_hash!=policy_hash(index,chunks):
        raise Conflict('shared preparation does not match current source or policy')
    packet=EvidencePacket.model_validate_json(prepared.packet_json)
    verify_seal(packet)
    if packet.source_case_id!=case_id:raise Conflict('shared packet belongs to another source case')
    masker_for_packet(packet)
    return packet

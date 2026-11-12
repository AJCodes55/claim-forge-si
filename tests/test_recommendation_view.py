"""Extra mode evidence is a scoped view, never a replacement sealed packet."""
import json
from pathlib import Path
from pydantic import TypeAdapter
import pytest
from adjudicator.contracts.enums import WorkflowMode
from adjudicator.contracts.schemas import ClaimInput, PolicyChunk
from adjudicator.llm.client import FakeModelClient, ModelReply
from adjudicator.workflows.baseline import build_packet, run_recommendation

FIX = Path(__file__).parent/'fixtures'


def prepared():
    claim = ClaimInput.model_validate_json((FIX/'contracts/ClaimInput__structured_ready.json').read_text())
    chunks = TypeAdapter(list[PolicyChunk]).validate_json((FIX/'policy_chunks_synthetic.json').read_text())
    packet = build_packet(claim, chunks)
    entries = [e.model_copy(update={'case_id':claim.case_id, 'run_id':'run-view'}) for e in packet.evidence]
    weather = entries[0].model_copy(update={'evidence_id':'ev_weather_view','kind':'WEATHER_CONTEXT',
        'payload':{'data':{'max_wind_gust_10m':42},'provenance':{'grid_cell':[32.78,-96.80],
        'requested_location_rounded':[32.78,-96.80]},'error':None}})
    return packet, [*entries, weather]


def test_recommender_uses_added_evidence_without_changing_source_or_sending_location():
    packet, entries = prepared()
    before = packet.model_dump_json()
    client = FakeModelClient([ModelReply(ok=True,model_id='fake',content=json.dumps({
        'proposed_outcome':'READY_FOR_REVIEW','findings':[{'category':'WEATHER','summary':'Regional context only',
        'evidence_ids':['ev_weather_view']}],'unresolved_issues':[]}))])
    result = run_recommendation(packet,client,case_id=packet.source_case_id,run_id='run-view',
        workflow_mode=WorkflowMode.FIXED_SEQUENCE_CONTROL,evidence=entries,questions=[])
    assert result.workflow_mode == 'FIXED_SEQUENCE_CONTROL' and result.packet_hash == packet.packet_hash
    assert result.findings[0].evidence_ids == ['ev_weather_view']
    sent = client.calls[0]['user']
    assert 'ev_weather_view' in sent and 'max_wind_gust_10m' in sent
    assert 'grid_cell' not in sent and 'requested_location_rounded' not in sent
    assert packet.model_dump_json() == before


def test_scoped_view_cannot_supply_foreign_run_evidence():
    packet, entries = prepared()
    entries[-1] = entries[-1].model_copy(update={'run_id':'other'})
    client = FakeModelClient([])
    with pytest.raises(ValueError,match='scope'):
        run_recommendation(packet,client,case_id=packet.source_case_id,run_id='run-view',
            workflow_mode=WorkflowMode.FIXED_SEQUENCE_CONTROL,evidence=entries,questions=[])
    assert not client.calls

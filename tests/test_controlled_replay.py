"""Trusted finite replay controls cannot change destination or leak context."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from adjudicator.tools import weather

TIME=datetime(2024,5,28,17,tzinfo=ZoneInfo('America/Chicago'))

def wind(mode='REPLAYED'):
    return weather.fetch_wind(32.78,-96.8,TIME,'America/Chicago',mode=mode)


def test_timeout_is_explicit_replayed_evidence_and_resets_after_exception(monkeypatch):
    monkeypatch.setattr(weather,'_fetch',lambda *a,**kw:pytest.fail('controlled replay used network'))
    ordinary=wind()
    with pytest.raises(RuntimeError):
        with weather.replay_scenario(fault='TIMEOUT'):
            tool=wind();assert tool.status=='TIMEOUT' and tool.provenance_mode=='REPLAYED'
            assert tool.provenance['fault_injection']=='TIMEOUT'
            raise RuntimeError('synthetic failure')
    assert wind().status==ordinary.status


def test_wrong_fixture_binding_and_live_mode_fail_without_network(monkeypatch):
    monkeypatch.setattr(weather,'_fetch',lambda *a,**kw:pytest.fail('replay context used network'))
    with weather.replay_scenario(fixture_key='0'*64):assert wind().status=='ERROR'
    with weather.replay_scenario(fault='TIMEOUT'):assert wind(mode='LIVE').status=='ERROR'


def test_concurrent_contexts_do_not_share_fault_state():
    import threading
    barrier=threading.Barrier(2)
    def scoped(fault):
        with weather.replay_scenario(fault=fault):barrier.wait(timeout=5);return wind().status
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending=pool.submit(scoped,'TIMEOUT');normal=pool.submit(scoped,None)
        assert pending.result()=='TIMEOUT' and normal.result()!='TIMEOUT'


@pytest.mark.parametrize('options',[{'fault':'EXECUTE_URL'},{'fixture_key':'../private'},{'fixture_key':True}])
def test_unsupported_source_controls_reject(options):
    with pytest.raises(ValueError):
        with weather.replay_scenario(**options):pass

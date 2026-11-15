import json
from datetime import UTC, datetime, timedelta

import httpx

from adjudicator.contracts.enums import ProvenanceMode, ToolStatus
from adjudicator.tools.weather import fetch_wind

INCIDENT = datetime.fromisoformat("2024-05-28T17:00:00-05:00")  # 22:00 UTC
T0 = int(datetime(2024, 5, 28, tzinfo=UTC).timestamp())


def archive_body(speeds, gusts):
    n = len(speeds)
    return {
        "latitude": 32.8, "longitude": -96.8, "elevation": 140.0,
        "hourly_units": {"time": "unixtime", "wind_speed_10m": "mp/h", "wind_gusts_10m": "mp/h"},
        "hourly": {"time": [T0 + 3600 * h for h in range(n)], "wind_speed_10m": speeds, "wind_gusts_10m": gusts},
    }


def client_for(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def call(tmp_path, handler=None, **kw):
    kw.setdefault("mode", ProvenanceMode.LIVE)
    return fetch_wind(32.78, -96.8, kw.pop("when", INCIDENT), kw.pop("tz", "America/Chicago"),
                      client=client_for(handler) if handler else None,
                      cache_dir=tmp_path / "cache", fixture_dir=tmp_path / "fixtures", **kw)


def test_supported_query_and_utc_window(tmp_path):
    seen = {}

    def handler(req):
        seen.update(req.url.params)
        speeds = [5.0] * 48
        speeds[22] = 41.0  # 22:00 UTC = 17:00 CDT
        return httpx.Response(200, json=archive_body(speeds, [s * 1.5 for s in speeds]))

    r = call(tmp_path, handler)
    assert r.status == ToolStatus.OK and r.provenance_mode == ProvenanceMode.LIVE
    assert seen["start_date"] == "2024-05-28" and seen["end_date"] == "2024-05-29" and seen["timezone"] == "UTC"
    assert r.data["max_wind_speed_10m"] == 41.0 and r.data["max_wind_gust_10m"] == 61.5
    assert r.data["hours_in_window"] == 13  # 16:00..04:00 UTC inclusive
    assert r.provenance["data_type"] == "MODELED_REANALYSIS" and r.provenance["requested_location_rounded"] == [32.78, -96.8]
    assert any("never evidence of fraud" in x for x in r.limitations)


def test_no_data(tmp_path):
    r = call(tmp_path, lambda req: httpx.Response(200, json=archive_body([None] * 48, [None] * 48)))
    assert r.status == ToolStatus.NO_DATA and r.evidence_id is None


def test_bad_coordinates_never_call_source(tmp_path):
    def boom(req):
        raise AssertionError("must not call source")

    r = fetch_wind(95.0, 0.0, INCIDENT, "America/Chicago", client=client_for(boom), cache_dir=tmp_path)
    assert r.status == ToolStatus.INVALID_INPUT


def test_future_time_and_bad_timezone(tmp_path):
    assert call(tmp_path, when=datetime.now(UTC) + timedelta(days=2)).status == ToolStatus.INVALID_INPUT
    assert call(tmp_path, tz="Mars/Olympus").status == ToolStatus.INVALID_INPUT


def test_source_400_is_invalid_input(tmp_path):
    r = call(tmp_path, lambda req: httpx.Response(400, json={"error": True, "reason": "Parameter out of range"}))
    assert r.status == ToolStatus.INVALID_INPUT and "HTTP 400" in r.error
    assert "Parameter out of range" not in r.error


def test_source_error(tmp_path):
    assert call(tmp_path, lambda req: httpx.Response(503)).status == ToolStatus.ERROR
    assert call(tmp_path, lambda req: httpx.Response(200, content=b"not json")).status == ToolStatus.ERROR


def test_timeout(tmp_path):
    def slow(req):
        raise httpx.ReadTimeout("slow", request=req)

    r = call(tmp_path, slow)
    assert r.status == ToolStatus.TIMEOUT and "did not respond" in r.error


def test_oversized_response(tmp_path):
    r = call(tmp_path, lambda req: httpx.Response(200, content=b" " * 1_000_001))
    assert r.status == ToolStatus.ERROR and "size limit" in r.error


def test_cached_keeps_original_provenance(tmp_path):
    first = call(tmp_path, lambda req: httpx.Response(200, json=archive_body([10.0] * 48, [15.0] * 48)))

    def boom(req):
        raise AssertionError("cache hit must not call source")

    second = call(tmp_path, boom, mode=ProvenanceMode.CACHED)
    assert second.provenance_mode == ProvenanceMode.CACHED
    assert second.provenance["retrieved_at"] == first.provenance["retrieved_at"]


def test_cached_miss_fetches_live_and_labels_live(tmp_path):
    r = call(tmp_path, lambda req: httpx.Response(200, json=archive_body([10.0] * 48, [15.0] * 48)), mode=ProvenanceMode.CACHED)
    assert r.provenance_mode == ProvenanceMode.LIVE


def test_replay_labeled_and_missing_fixture_is_error(tmp_path):
    missing = call(tmp_path, mode=ProvenanceMode.REPLAYED)
    assert missing.status == ToolStatus.ERROR and "no replay fixture" in missing.error

    call(tmp_path, lambda req: httpx.Response(200, json=archive_body([10.0] * 48, [15.0] * 48)))
    (tmp_path / "fixtures").mkdir()
    for f in (tmp_path / "cache").iterdir():
        (tmp_path / "fixtures" / f.name).write_text(f.read_text())
    r = call(tmp_path, mode=ProvenanceMode.REPLAYED)
    assert r.status == ToolStatus.OK and r.provenance_mode == ProvenanceMode.REPLAYED
    assert json.loads(r.model_dump_json())["provenance_mode"] == "REPLAYED"

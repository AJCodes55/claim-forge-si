"""FR05/FR06 Open-Meteo historical archive adapter. Never raises into the workflow.

LIVE fetches and writes the cache. CACHED reads the cache (label CACHED, original
retrieved_at kept); on miss it fetches live and labels the result LIVE. REPLAYED reads
committed fixtures only; a missing fixture is ERROR, never a silent live call.
"""

import hashlib
from contextlib import contextmanager
from contextvars import ContextVar
import json
import math
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

from adjudicator.contracts.enums import ProvenanceMode, ToolStatus
from adjudicator.contracts.schemas import ToolResult

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"  # fixed destination
SOURCE_VERSION = "open-meteo-archive-v1"
VARIABLES = "wind_speed_10m,wind_gusts_10m"
WINDOW = timedelta(hours=6)
MAX_RESPONSE_BYTES = 1_000_000
EARLIEST = datetime(1940, 1, 1, tzinfo=UTC)
CACHE_DIR = Path("var/weather_cache")
FIXTURE_DIR = Path("data/weather_fixtures")
LIMITATIONS = [
    "Modeled reanalysis on a regional grid, not a station observation.",
    "Regional wind values cannot prove or disprove property-level roof damage; missing or low values are never evidence of fraud.",
]


_REPLAY_SCENARIO=ContextVar('trusted_replay_scenario',default=None)

@contextmanager
def replay_scenario(*,fixture_key=None,fault=None):
    """Finite private harness context; never derived from narrative/tool text.

    Context-local state keeps normal app calls and concurrent sessions independent.
    No URLs, executable arguments or network fallback can be supplied here.
    """
    if fixture_key is not None and (not isinstance(fixture_key,str) or len(fixture_key)!=64 or any(c not in '0123456789abcdef' for c in fixture_key)):
        raise ValueError('invalid replay fixture key')
    if fault not in (None,'TIMEOUT'):raise ValueError('unsupported replay fault')
    token=_REPLAY_SCENARIO.set((fixture_key,fault))
    try:yield
    finally:_REPLAY_SCENARIO.reset(token)


def _valid_response(value) -> bool:
    """Validate untrusted live/cache/replay data before arithmetic or projection.

    Never coerce source strings into numbers or allow truncated zip results to
    masquerade as complete weather. Additional source fields remain unused.
    """
    if not isinstance(value, dict):
        return False
    hourly = value.get('hourly') if value.get('hourly') is not None else {}
    units = value.get('hourly_units') if value.get('hourly_units') is not None else {}
    if not isinstance(hourly, dict) or not isinstance(units, dict):
        return False
    arrays = [hourly.get(key, []) for key in ('time', 'wind_speed_10m', 'wind_gusts_10m')]
    if any(not isinstance(a, list) or len(a) > 10_000 for a in arrays):
        return False
    if len({len(a) for a in arrays}) != 1:
        return False
    def finite(number):
        try:
            return type(number) in (int, float) and math.isfinite(number)
        except OverflowError:
            return False
    if any(not finite(t) for t in arrays[0]) or any(a >= b for a, b in zip(arrays[0], arrays[0][1:])):
        return False
    for numbers, key in zip(arrays[1:], ('wind_speed_10m', 'wind_gusts_10m')):
        if any(n is not None and (not finite(n) or n < 0) for n in numbers):
            return False
        if any(n is not None for n in numbers) and units.get(key) not in ('mp/h', 'mph'):
            return False
    for key in ('latitude', 'longitude', 'elevation'):
        if value.get(key) is not None and not finite(value[key]):
            return False
    return True


def fetch_wind(
    latitude: float,
    longitude: float,
    incident_time: datetime,
    timezone: str,
    *,
    mode: ProvenanceMode = ProvenanceMode.LIVE,
    client: httpx.Client | None = None,
    timeout_s: float = 5.0,
    cache_dir: Path = CACHE_DIR,
    fixture_dir: Path = FIXTURE_DIR,
) -> ToolResult:
    started = datetime.now(UTC)
    t0 = time.monotonic()
    attempt_id = f"att_{uuid.uuid4().hex[:12]}"

    def result(status: ToolStatus, **kw) -> ToolResult:
        return ToolResult(
            tool_name="weather", attempt_id=attempt_id, status=status, provenance_mode=mode,
            started_at=started, completed_at=datetime.now(UTC), latency_ms=int((time.monotonic() - t0) * 1000), **kw,
        )

    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        return result(ToolStatus.INVALID_INPUT, error="coordinates out of range")
    if incident_time.tzinfo is None:
        return result(ToolStatus.INVALID_INPUT, error="incident_time must be timezone-aware")
    try:
        ZoneInfo(timezone)
    except Exception:
        return result(ToolStatus.INVALID_INPUT, error="invalid IANA timezone")
    if not EARLIEST <= incident_time <= datetime.now(UTC):
        return result(ToolStatus.INVALID_INPUT, error="incident_time outside archive range (1940 to now)")

    start, end = (incident_time - WINDOW).astimezone(UTC), (incident_time + WINDOW).astimezone(UTC)
    params = {
        "latitude": round(latitude, 4), "longitude": round(longitude, 4),
        "start_date": start.date().isoformat(), "end_date": end.date().isoformat(),
        "hourly": VARIABLES, "wind_speed_unit": "mph", "timezone": "UTC", "timeformat": "unixtime",
    }
    key = hashlib.sha256(json.dumps([SOURCE_VERSION, params], sort_keys=True).encode()).hexdigest()
    scenario=_REPLAY_SCENARIO.get()
    if scenario is not None:
        expected,fault=scenario
        if mode!=ProvenanceMode.REPLAYED:
            return result(ToolStatus.ERROR,error='controlled replay cannot use live or cached source mode')
        if expected is not None and key!=expected:
            return result(ToolStatus.ERROR,error='approved replay fixture does not match structured query')
        if fault=='TIMEOUT':
            return result(ToolStatus.TIMEOUT,error='predeclared replay timeout fault',provenance={'fault_injection':'TIMEOUT'})
    stored = None
    if mode in (ProvenanceMode.CACHED, ProvenanceMode.REPLAYED):
        path = (fixture_dir if mode == ProvenanceMode.REPLAYED else cache_dir) / f"{key}.json"
        if path.is_file():
            try:
                stored = json.loads(path.read_text())
            except (OSError, ValueError, RecursionError):
                return result(ToolStatus.ERROR, error="stored weather record could not be read")
        elif mode == ProvenanceMode.REPLAYED:
            return result(ToolStatus.ERROR, error=f"no replay fixture for query key {key[:12]}")

    if stored is None:
        mode = ProvenanceMode.LIVE
        stored, err = _fetch(params, client, timeout_s)
        if err:
            return result(err[0], error=err[1])
        cache_dir.mkdir(parents=True, exist_ok=True)
        (cache_dir / f"{key}.json").write_text(json.dumps(stored, indent=1))

    if (not isinstance(stored, dict) or not _valid_response(stored.get('response'))
            or not isinstance(stored.get('retrieved_at'), str) or len(stored['retrieved_at']) > 64):
        return result(ToolStatus.ERROR, error="weather record failed source validation")
    resp = stored["response"]
    hourly, units = resp.get("hourly") or {}, resp.get("hourly_units") or {}
    lo, hi = start.timestamp(), end.timestamp()
    rows = [
        (s, g) for t, s, g in zip(hourly.get("time", []), hourly.get("wind_speed_10m", []), hourly.get("wind_gusts_10m", []))
        if lo <= t <= hi
    ]
    speeds = [s for s, _ in rows if s is not None]
    gusts = [g for _, g in rows if g is not None]
    provenance = {
        "source": "Open-Meteo Historical Weather API", "url": ARCHIVE_URL, "source_version": SOURCE_VERSION,
        "data_type": "MODELED_REANALYSIS", "retrieved_at": stored["retrieved_at"], "query_key": key,
        "requested_location_rounded": [round(latitude, 2), round(longitude, 2)],
        "grid_cell": [resp.get("latitude"), resp.get("longitude")], "grid_elevation_m": resp.get("elevation"),
        "window_utc": [start.isoformat(), end.isoformat()],
    }
    if not speeds and not gusts:
        return result(ToolStatus.NO_DATA, error="source returned no values for the incident window", provenance=provenance, limitations=LIMITATIONS)
    data = {
        "max_wind_speed_10m": max(speeds, default=None), "max_wind_gust_10m": max(gusts, default=None),
        "units": {"wind_speed_10m": units.get("wind_speed_10m"), "wind_gusts_10m": units.get("wind_gusts_10m")},
        "hours_in_window": len(rows), "hours_missing": len(rows) - min(len(speeds), len(gusts)),
    }
    return result(ToolStatus.OK, evidence_id=f"ev_wx_{uuid.uuid4().hex[:12]}", data=data, provenance=provenance, limitations=LIMITATIONS)


def _fetch(params: dict, client: httpx.Client | None, timeout_s: float):
    """Return (stored_record, None) or (None, (status, sanitized_error))."""
    own = client is None
    client = client or httpx.Client()
    try:
        with client.stream("GET", ARCHIVE_URL, params=params, timeout=timeout_s, follow_redirects=False) as r:
            body = b""
            for chunk in r.iter_bytes():
                body += chunk
                if len(body) > MAX_RESPONSE_BYTES:
                    return None, (ToolStatus.ERROR, "response exceeded size limit")
        if r.status_code == 400:
            # Source error prose can contain identifiers or instructions. Report
            # only the application-owned status; never echo the remote body.
            return None, (ToolStatus.INVALID_INPUT, "source rejected query (HTTP 400); check parameter values")
        if r.status_code != 200:
            return None, (ToolStatus.ERROR, f"source HTTP {r.status_code}")
        payload = _json(body)
        if not payload:
            return None, (ToolStatus.ERROR, "source returned invalid JSON")
        if not _valid_response(payload):
            return None, (ToolStatus.ERROR, "weather response failed source validation")
        return {"source_version": SOURCE_VERSION, "retrieved_at": datetime.now(UTC).isoformat(), "params": params, "response": payload}, None
    except httpx.TimeoutException:
        return None, (ToolStatus.TIMEOUT, f"source did not respond within {timeout_s}s")
    except httpx.HTTPError as e:
        return None, (ToolStatus.ERROR, f"network error: {type(e).__name__}")
    finally:
        if own:
            client.close()


def _json(body: bytes) -> dict:
    try:
        value = json.loads(body)
        return value if isinstance(value, dict) else {}
    except (ValueError, RecursionError):
        return {}

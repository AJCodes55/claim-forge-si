import httpx
from fastapi.testclient import TestClient

from adjudicator.api.app import create_app
from adjudicator.contracts.enums import ProvenanceMode
from test_api import BASE, index
from test_api_runtime import settings


ADDRESS = '4600 Silver Hill Rd, Washington, DC 20233'


def test_offline_address_lookup_never_calls_provider(tmp_path, index, monkeypatch):
    def unexpected(*args, **kwargs):
        raise AssertionError('offline lookup called the provider')

    monkeypatch.setattr(httpx, 'stream', unexpected)
    with TestClient(create_app(settings(tmp_path), index=index), base_url=BASE) as client:
        assert client.get('/api/config').json()['address_lookup'] == 'DEMO'
        assert client.post('/api/address-lookup', json={'address': ADDRESS}).status_code == 404


def test_live_address_lookup_projects_matches_and_sanitizes_failures(tmp_path, index, monkeypatch):
    calls = []

    def provider(request):
        calls.append(request)
        if len(calls) == 2:
            raise httpx.ReadTimeout(ADDRESS, request=request)
        matches = [{'matchedAddress': ADDRESS.upper(), 'coordinates': {'x': -76.92, 'y': 38.84},
                    'tigerLine': {'tigerLineId': 'internal'}}]
        if len(calls) == 3:
            matches = []
        if len(calls) == 4:
            matches[0]['coordinates']['y'] = 999
        return httpx.Response(200, json={'result': {'addressMatches': matches, 'input': {'address': ADDRESS}}})

    with httpx.Client(transport=httpx.MockTransport(provider)) as upstream:
        monkeypatch.setattr(httpx, 'stream', upstream.stream)
        config = settings(tmp_path).model_copy(update={'app_profile': 'live', 'weather_mode': ProvenanceMode.LIVE})
        with TestClient(create_app(config, index=index), base_url=BASE) as client:
            assert client.get('/api/config').json()['address_lookup'] == 'US_CENSUS'
            assert client.post('/api/address-lookup', json={'address': 'less\nvalid'}).status_code == 422
            assert client.post('/api/address-lookup', json={'address': ' ' * 10}).status_code == 422
            assert not calls
            response = client.post('/api/address-lookup', json={'address': ' ' + ADDRESS + ' '})
            assert response.json() == [{'address': ADDRESS.upper(), 'location': {'latitude': 38.84, 'longitude': -76.92}}]
            assert str(calls[0].url.copy_with(query=None)) == 'https://geocoding.geo.census.gov/geocoder/locations/onelineaddress'
            assert dict(calls[0].url.params) == {'address': ADDRESS, 'benchmark': 'Public_AR_Current', 'format': 'json'}
            unavailable = client.post('/api/address-lookup', json={'address': ADDRESS})
            assert unavailable.status_code == 503
            assert ADDRESS not in unavailable.text
            assert client.post('/api/address-lookup', json={'address': ADDRESS}).json() == []
            assert client.post('/api/address-lookup', json={'address': ADDRESS}).status_code == 503

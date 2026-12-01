import httpx
from fastapi.testclient import TestClient

from adjudicator.api.app import create_app
from adjudicator.contracts.enums import ProvenanceMode
from test_api import BASE, index
from test_api_runtime import settings


ADDRESS = '4600 Silver Hill Rd, Washington, DC 20233'
PARTIAL = '4600 Silver Hi'


def test_offline_address_lookup_never_calls_provider(tmp_path, index, monkeypatch):
    def unexpected(*args, **kwargs):
        raise AssertionError('offline lookup called the provider')

    monkeypatch.setattr(httpx, 'stream', unexpected)
    with TestClient(create_app(settings(tmp_path), index=index), base_url=BASE) as client:
        assert client.get('/api/config').json()['address_lookup'] == 'DEMO'
        assert client.post('/api/address-lookup', json={'address': ADDRESS}).status_code == 404


def feature(country='US', housenumber='4600', lat=38.84, lon=-76.93, city='Suitland'):
    return {'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [lon, lat]},
            'properties': {'osm_id': 1, 'countrycode': country, 'housenumber': housenumber,
                           'street': 'Silver Hill Road', 'city': city, 'state': 'MD', 'postcode': '20746'}}
def test_live_address_lookup_projects_matches_and_sanitizes_failures(tmp_path, index, monkeypatch):
    calls = []
    def provider(request):
        calls.append(request)
        if len(calls) == 2:
            raise httpx.ReadTimeout(PARTIAL, request=request)
        # Duplicate labels, non-US hits and results without a house number are dropped.
        features = [feature(), feature(), feature(country='CA'), feature(housenumber=None),
                    {**feature(city=None), 'properties': {**feature()['properties'], 'city': None, 'county': 'Prince George'}}]
        if len(calls) == 3:
            features = []
        if len(calls) == 4:
            features = [feature(lat=999)]
        return httpx.Response(200, json={'type': 'FeatureCollection', 'features': features})
    with httpx.Client(transport=httpx.MockTransport(provider)) as upstream:
        monkeypatch.setattr(httpx, 'stream', upstream.stream)
        config = settings(tmp_path).model_copy(update={'app_profile': 'live', 'weather_mode': ProvenanceMode.LIVE})
        with TestClient(create_app(config, index=index), base_url=BASE) as client:
            assert client.get('/api/config').json()['address_lookup'] == 'PHOTON'
            assert client.post('/api/address-lookup', json={'address': 'less\nvalid'}).status_code == 422
            assert client.post('/api/address-lookup', json={'address': ' ' * 10}).status_code == 422
            assert not calls
            response = client.post('/api/address-lookup', json={'address': ' ' + PARTIAL + ' '})
            assert response.json() == [
                {'address': '4600 Silver Hill Road, Suitland, MD 20746', 'location': {'latitude': 38.84, 'longitude': -76.93}},
                {'address': '4600 Silver Hill Road, Prince George, MD 20746', 'location': {'latitude': 38.84, 'longitude': -76.93}}]
            assert str(calls[0].url.copy_with(query=None)) == 'https://photon.komoot.io/api/'
            assert dict(calls[0].url.params) == {'q': PARTIAL, 'limit': '10', 'layer': 'house',
                                                 'bbox': '-180,18,-65,72', 'lang': 'en'}
            unavailable = client.post('/api/address-lookup', json={'address': PARTIAL})
            assert unavailable.status_code == 503
            assert PARTIAL not in unavailable.text
            assert client.post('/api/address-lookup', json={'address': PARTIAL}).json() == []
            assert client.post('/api/address-lookup', json={'address': PARTIAL}).status_code == 503

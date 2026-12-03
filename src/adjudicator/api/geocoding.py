"""Read-only adapter for Photon (OpenStreetMap) US address suggestions."""
import json
import httpx
from adjudicator.contracts.api import AddressMatch
from adjudicator.contracts.schemas import GeoCoordinates
PHOTON_URL = 'https://photon.komoot.io/api/'
# Rectangle around the 50 states (Hawaii to Maine, Alaska); Canada/Mexico hits are dropped below.
US_BBOX = '-180,18,-65,72'
MAX_RESPONSE_BYTES = 256 * 1024
class AddressLookupUnavailable(Exception):
    pass
def _label(p: dict) -> str:
    street = ' '.join(str(p[key]) for key in ('housenumber', 'street') if p.get(key))
    place = p.get('city') or p.get('town') or p.get('village') or p.get('county')
    region = ' '.join(str(p[key]) for key in ('state', 'postcode') if p.get(key))
    return ', '.join(part for part in (street, place, region) if part)
def lookup_address(address: str) -> list[AddressMatch]:
    # Called by POST /api/address-lookup as the user types (the browser debounces).
    # The address stays out of case intake. Only the selected coordinate pair
    # crosses that boundary. The provider and query options are fixed by code.
    # shortcut: Photon's public server is fair-use and OSM lacks some US house numbers; use a keyed provider for production.
    params = {'q': address, 'limit': '10', 'layer': 'house', 'bbox': US_BBOX, 'lang': 'en'}
    headers = {'User-Agent': 'adjudicator-local-prototype'}
    try:
        with httpx.stream('GET', PHOTON_URL, params=params, headers=headers, timeout=7,
                          follow_redirects=False) as response:
            response.raise_for_status()
            body = bytearray()
            for chunk in response.iter_bytes():
                if len(body) + len(chunk) > MAX_RESPONSE_BYTES:
                    raise ValueError('address lookup response exceeded size limit')
                body.extend(chunk)
        features = json.loads(body)['features']
        if not isinstance(features, list):
            raise ValueError('address lookup result must be a list')
        matches, seen = [], set()
        for feature in features:
            p = feature['properties']
            label = _label(p)
            # Only complete US street addresses; OSM often repeats one address as several objects.
            if p.get('countrycode') != 'US' or not p.get('housenumber') or not p.get('street') or label in seen:
                continue
            seen.add(label)
            lon, lat = feature['geometry']['coordinates']
            matches.append(AddressMatch(address=label, location=GeoCoordinates.model_validate(
                {'latitude': lat, 'longitude': lon}, strict=True)))
            if len(matches) == 5:
                break
        return matches
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        # The upstream URL and errors can contain the submitted street address.
        raise AddressLookupUnavailable from None

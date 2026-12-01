"""Read-only adapter for the Census Bureau's single US address lookup."""
import json

import httpx

from adjudicator.contracts.api import AddressMatch
from adjudicator.contracts.schemas import GeoCoordinates


CENSUS_URL = 'https://geocoding.geo.census.gov/geocoder/locations/onelineaddress'
MAX_RESPONSE_BYTES = 64 * 1024


class AddressLookupUnavailable(Exception):
    pass


def lookup_address(address: str) -> list[AddressMatch]:
    # The address stays out of case intake. Only the selected coordinate pair
    # crosses that boundary. The provider and query options are fixed by code.
    params = {'address': address, 'benchmark': 'Public_AR_Current', 'format': 'json'}
    try:
        with httpx.stream('GET', CENSUS_URL, params=params, timeout=7, follow_redirects=False) as response:
            response.raise_for_status()
            body = bytearray()
            for chunk in response.iter_bytes():
                if len(body) + len(chunk) > MAX_RESPONSE_BYTES:
                    raise ValueError('address lookup response exceeded size limit')
                body.extend(chunk)
        matches = json.loads(body)['result']['addressMatches']
        if not isinstance(matches, list):
            raise ValueError('address lookup result must be a list')
        return [
            AddressMatch(address=match['matchedAddress'], location=GeoCoordinates.model_validate(
                {'latitude': match['coordinates']['y'], 'longitude': match['coordinates']['x']}, strict=True))
            for match in matches[:5]
        ]
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        # The upstream URL and errors can contain the submitted street address.
        raise AddressLookupUnavailable from None

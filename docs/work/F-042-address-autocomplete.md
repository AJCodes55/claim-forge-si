# F-042: Live property-address suggestions as you type
Status: DONE (local commit, not pushed)
Owner: AJ with Kiro · Started: 2026-12-01 · Rollback point: 6f4882b
Plan reference: Phase 4B, FR01
## Scope
AJ asked for a US address dropdown that completes partial input. The Census
Geocoder (F-041) only matches nearly complete addresses after **Find address**.
Live mode now shows up to five suggestions under the property address field
while the user types. Offline mode keeps the synthetic catalog unchanged.
Out of scope: Google Places (needs a key and billing), saving the street address.
## Steps
1. [x] `api/geocoding.py`: query Photon (`photon.komoot.io`, OpenStreetMap) with
   `layer=house`, a US bounding box and `limit=10`; keep US results with a house
   number and street, drop duplicate labels, return at most five.
2. [x] `api/app.py`: `/api/config` reports `address_lookup: PHOTON` in live mode.
3. [x] UI: ARIA combobox and listbox replace the Find address button and match
   select. 300 ms debounce, minimum five characters, stale requests aborted,
   arrow keys, Enter, Escape, click. Editing clears the chosen match.
4. [x] Tests: `tests/test_address_lookup.py` uses Photon GeoJSON.
## Tried
- Browser `<datalist>` for live results: dropped. Chrome hides options that do
  not contain the typed text, so "Dr Aus" hid "Drive, Austin".
- Nominatim: its usage policy forbids autocomplete.
## Verification
- `env -u MAX_TOKENS uv run pytest -q`: 1321 passed, 2 existing skips, 1 existing warning.
- `node --test tests/ui/*.test.mjs`: 82 passed.
- `scripts/check_local_release.py`: PASS, nine checks.
- Live server, real Photon: "110 Inner Campus Dr Aus" returned
  "110 Inner Campus Drive, Austin, Texas 78705"; "4600 Silver Hi" and
  "1600 Pennsylvania Ave" returned five US matches each.
- Headless Chrome on the live server: typing showed the list (`aria-expanded=true`),
  ArrowDown + Enter filled the full address and closed the list, Backspace cleared
  the selection. Only console error: the existing missing `/favicon.ico`.
- No model calls and no investigation were run.
## Pick-up notes
OSM misses some US house numbers (for example 350 Fifth Ave, New York). The
public Photon server is fair-use. Each pause in typing sends the partial address
to Photon, a third-party service; keep to synthetic or public addresses.

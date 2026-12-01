# F-041 Property address in claim intake

Branch `feature/app-updates`. Base `dcbd159`.
Plan reference — Phase 4B and FR01.

The user types or selects a fictional US property address from seven catalog
entries that cover all development locations. The form matches a complete
address and sends its exact coordinate pair to the existing intake route.
Weather checks use the saved coordinates. The address itself stays in the
browser.

Samples and matching saved claims show the catalog address. A saved claim with
an unmatched location keeps its coordinates and displays a read-only
unavailable-address message. New claims with unrecognized addresses stop at
the address field. The catalog runs offline.

Targeted checks cover all 12 development locations, reject unmatched inputs,
and verify saved coordinates using the existing API.

Verification on macOS — 81 JavaScript tests and 20 focused Python tests passed.
The nine-group offline release gate passed. Chromium verified address
suggestions, rejected a partial address, saved the matched coordinates without
the street address, retrieved replayed weather, and returned to a saved invoice
for a location outside the catalog.

Live follow-up — **Find address** sends the full address to the US Census
Geocoder. Select a returned address to use its approximate coordinates.
Editing the address clears the selected match. The endpoint is disabled in
offline mode. The CLI suppresses HTTP client request logs because the
provider uses a query string. Coordinates are the only location values saved
with a claim.

Live browser verification used the Census documentation's public agency
address. It confirmed matching, rejection after editing, and saving coordinates
without the street address. The live weather tool returned OK for that location.

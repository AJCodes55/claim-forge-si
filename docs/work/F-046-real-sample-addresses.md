# F-046: Real addresses for sample locations
Status: DONE (local commit, not pushed)
Owner: AJ with Kiro · Started: 2026-12-03 · Rollback point: 2251056
Plan reference: Phase 4B, FR01
## Scope
Replace the "Demo Wind Lane" labels in `ui/intake.mjs` with real public addresses
near each exact fixture point. Only the labels change; coordinates do not.
| Point | Address | Distance | Place |
| --- | --- | --- | --- |
| 29.76, -95.37 | 901 Bagby Street, Houston, TX 77002 | 63 m | Houston City Hall |
| 26.55, -97.43 | Mansfield Drive, Port Mansfield, TX 78598 | 588 m | street only |
| 32.78, -96.8 | 1321 Commerce Street, Dallas, TX 75202 | 20 m | The Adolphus hotel |
| 28.95, -95.36 | 1019 West 6th Street, Freeport, TX 77541 | 49 m | St Mary's church |
| 30.09, -93.74 | 205 Border Street, Orange, TX 77630 | 372 m | Orange County Sheriff |
| 28.02, -97.05 | 507 South Austin Street, Rockport, TX 78382 | 202 m | business |
| 30.27, -97.74 | 200 East 8th Street, Austin, TX 78701 | 27 m | Central Presbyterian Church |
The old "Lake Jackson" label is now Freeport, which matches DEV-004's weather_event.
## Verification
- `node --test tests/ui/*.test.mjs`: 83 passed (all 12 dev cases round-trip coordinates).
- `env -u MAX_TOKENS uv run pytest -q`: 1322 passed, 2 skips. Release gate PASS.
- Chrome on live server 8031: seven samples show the new addresses, no page errors.
## Pick-up notes
Saved claims show the new label on reload because the label is derived from
coordinates. Distances are from Photon on 2026-12-03.

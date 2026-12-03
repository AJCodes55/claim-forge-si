# F-043: Simpler findings panel
Status: DONE (local commit, not pushed)
Owner: AJ with Kiro · Started: 2026-12-03 · Rollback point: 44183b3
Plan reference: Phase 4 UI polish (UI files only)
## Scope
AJ asked to declutter the result card. Removed from each finding the
"Source location / Semantic support / Method" line and the evidence-ID source
buttons. Removed the Exports section (masked evidence and trace downloads).
Kept: quotes with page and section, View source evidence, Evidence checks.
The export API routes and `session.evidence()/trace()` remain; only the buttons are gone.
## Verification
- `node --test tests/ui/*.test.mjs`: 82 passed.
- `env -u MAX_TOKENS uv run pytest -q`: 1321 passed, 2 existing skips.
- `scripts/check_local_release.py`: PASS, nine checks.
- Headless Chrome on saved DEV-006 run: no "Source location" text, 0 finding
  buttons, no Exports section, View source evidence present, no page errors.

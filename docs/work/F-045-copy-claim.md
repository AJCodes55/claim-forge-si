# F-045: Copy to new claim
Status: DONE (local commit, not pushed)
Owner: AJ with Kiro · Started: 2026-12-03 · Rollback point: 8e1911b
Plan reference: Phase 4 intake UI
## Scope
AJ wanted to fix a saved claim (DEV-005: add the missing tax) without retyping it.
Saved claims stay immutable (results are bound to their exact inputs). A
**Copy to new claim** button on any saved claim fills the new-claim form with its
narrative, incident date/time/zone, location, policy dates and amounts, and the
human-confirmed invoice, under a fresh ID (`<original prefix>-<8 hex>`). The user
edits and saves it as a new claim; the original is untouched.
- Copies are STRUCTURED_ENTRY. Only confirmed invoice values are copied; an
  unconfirmed PDF draft is not, so the confirmation gate cannot be skipped.
- Catalog locations reuse the demo address. Other saved coordinates appear as
  "Copied location <lat>, <lon>" (live mode) and are submitted unchanged.
Out of scope: editing a claim in place / claim versions (option B, 4-6 h).
No API, schema or storage change.
## Verification
- `node --test tests/ui/*.test.mjs`: 83 passed (new copy test).
- `env -u MAX_TOKENS uv run pytest -q`: 1322 passed, 2 existing skips. Release gate PASS.
- Offline Chrome, fresh DB: saved DEV-005 -> Copy -> all fields filled, new ID,
  added tax 0.0825 / 1144.28 -> save -> arithmetic CONSISTENT, no invoice gaps;
  original still has no tax, version unchanged.
- Live server 8031: copying the 2810 Salado St claim kept its coordinates
  (not saved).

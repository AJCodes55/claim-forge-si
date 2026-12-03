# F-047: Hide the SYNTHETIC: marker in sample stories
Status: DONE (local commit, not pushed)
Owner: AJ with Kiro · Started: 2026-12-03 · Rollback point: c62c4ad
Plan reference: Phase 4 intake UI
## Scope
AJ asked to remove "SYNTHETIC" from the sample case stories. The dataset files
are not edited: `tests/test_cases.py` requires every narrative to start with
`SYNTHETIC:` as the synthetic-data marker, and the follow-up runs used these exact
texts. Instead `api/dev_cases.py` strips the leading marker when it projects a
development case for the form. The "Open example" story drops it too.
## Verification
- `tests/test_dev_case_picker.py`: 4 passed (no SYNTHETIC in any of 12 projections).
- Full suite: 1322 passed, 2 skips. UI tests 83 passed. Release gate PASS.
- Chrome on live 8031: 12/12 samples show the story without SYNTHETIC; no page errors.
## Pick-up notes
Claims saved from the form no longer carry the marker. Claims saved earlier keep it.

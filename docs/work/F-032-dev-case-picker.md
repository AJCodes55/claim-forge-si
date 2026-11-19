# F-032: development-case picker in the UI

Status: DONE (verified locally; commit/push under standing authorization)
Owner: AJ with Kiro · Started: 2026-11-17 · Rollback point: e4c1164 (merged PR #22)
Branch: feature/phase4-dev-case-picker
Plan reference: PLAN.md 4B/4E; TEAM_FOLLOWUPS.md "Existing case datasets in the UI"

## Scope
Let the local UI load the 12 synthetic development cases into the intake form.
Requirements from TEAM_FOLLOWUPS: route through existing typed intake/upload/PDF
confirmation, keep source lineage and isolated run identity, keep labels out, no
client-controlled file paths, core/attack stay in the evaluation harness.

Out of scope: UI design polish (still deferred), core/attack in the UI, DB lineage column.

## Steps
1. [x] src/adjudicator/api/dev_cases.py: allowlisted projection, bounded PDF bytes
2. [x] src/adjudicator/api/app.py: GET /api/dev-cases, /{id}, /{id}/invoice.pdf
3. [x] src/adjudicator/ui/index.html, app.mjs: sidebar select + load button
4. [x] tests/test_dev_case_picker.py
5. [x] Docs: API.md, INTAKE_UI.md, ARCHITECTURE, FLOW, ROLLBACK, D-078, TEAM_FOLLOWUPS, HANDOVER

## Verification
- `uv run pytest -q tests/test_dev_case_picker.py`: 4 passed. Covers the 12-case
  listing, no grader-only fields or outcome labels in any response, CORE/ATK/unknown/
  traversal IDs rejected, reading saves nothing, DEV-001 saves VALIDATED through
  /api/cases, DEV-002 PDF bytes match the file, upload and reach
  AWAITING_INPUT_CONFIRMATION, other-split/missing/other-policy files and escaping
  or oversized PDF references rejected.
- Full suite (macOS): 1281 passed, two Windows-only skips, one existing warning, 85.58 s.
- `scripts/check_local_release.py`: PASS, nine groups (var/release-checks/check-1ynlwrx0).
- Headless Chrome via DevTools on an offline server (private var/picker-check DB):
  picker shows 12 cases; DEV-001 -> DEV-001-fdd7d746, three lines, total 14575.86,
  deductible 2500.00, saved as Intake validated, picker then hidden; DEV-002 ->
  PDF_UPLOAD with DEV-002.pdf (1103 bytes) attached, upload reached Human confirmation
  required; zero console errors or exceptions.

## Pick-up notes
- Lineage is the case-ID prefix only; it is not stored as a separate field.
- Needs a source checkout (repository-relative data/ path, like weather fixtures).

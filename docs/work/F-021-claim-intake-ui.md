# F-021: Phase 4 Chunk 2 — claim input and validation UI

Status: IMPLEMENTED AND VERIFIED; user authorized checkpoint commit/push on 2026-11-16
Branch: feature/phase4-claim-intake-ui
Base/rollback: dad06b0 (PR #11 merged; includes F-020 ac5706b)
Requirements: PLAN 4B, intake slice of 4E; SRS FR01/FR13/FR14 and SEC05.

## Scope and completion gates

Serve a local, responsive plain HTML/CSS/JavaScript intake screen through the
existing API server. Structured entry and PDF upload are mutually exclusive per
claim. Use the pinned policy from /api/config. Capture exact offset timestamp,
IANA timezone, coordinates, narrative, optional declarations and authoritative
invoice fields. Money/quantity/rate strings are never computed with browser float
arithmetic or silently rounded/autofilled. Validate common constraints locally;
server contracts remain authoritative, including timezone/offset agreement.

Upload actual bytes to a case-scoped opaque artifact; never accept file paths.
Show extraction gaps/warnings/page provenance. Require explicit human review and
confirmation (with discrepancy note when needed); retry the identical confirmation
with its saved action ID after an uncertain response. Preserve in-page edits on
validation/transport failures and prevent accidental mode/case switching after
submission. Saved cases reload from the backend after refresh without dispatching
investigation. Display validated/awaiting-confirmation states honestly.

Mount only allowlisted UI resources, not upload/runtime/repository directories.
No inline scripts, unsafe HTML interpolation, third-party assets or browser
persistent storage of claim contents. Explicit new-claim action before clearing
unsaved work. No model calls on page load, intake, confirmation or reload.
Progress/evidence, investigation controls and human triage review are later chunks.

## Verification plan

Meaningful API/resource/packaging checks plus JavaScript payload, precision,
validation and retry tests. Browser checks cover structured submission, invalid
input preservation, PDF upload/edit/confirmation/reload, duplicate/conflicting
submissions, safe rendering and narrow/mobile layout where browser access permits.
Use isolated synthetic data and offline fake-model/replayed server only. Run
relevant regressions, then full offline suite. No frozen workflows, paid calls,
working-DB migration, staging, commits or pushes in this chunk.


## Implementation and decisions

Added packaged plain HTML/CSS/ES modules and four allowlisted resource routes to
F-020's server. No new dependency or migration. Added optional scoped artifact
metadata to CaseDetail to retain SHA-256/page/size visibility after reload, with
no raw paths/bytes. Built the complete intake/structured/PDF/confirmation/saved
view without exposing later investigation/review controls. Financial strings and
unknown-versus-zero values remain exact; the backend's authoritative contracts,
confirmation CAS and immutable invoice versions remain unchanged.

Browser errors preserve values; mutations freeze editing/duplicate clicks. Lost
save acknowledgements reconcile only the original matching claim/declarations;
proven 404 or different-ID ownership unlocks existing values deliberately. Lost
confirmation acknowledgements retry the original payload/action. Discarding edits
requires an explicit in-page dialog. Saved case references reload from a URL
fragment; private input/attempts are not persisted in browser storage.

## Evidence

- Full offline suite: **1074 passed, two existing Windows skips, one existing
  Starlette/httpx compatibility warning in 111.01s**. Focused UI/API: **40 passed
  in 17.03s**. Explicit Node suite: **37 passed**; Node reporter made explicit
  after the initial wrapper assumed TAP while local Node defaulted to spec.
- Native browser: structured save; exact-precision and backend timezone rejection
  with values kept; PDF upload/diagnostics/correction/note/checkbox/confirmation;
  immutable version 2 reload; duplicate-ID reconciliation without overwrite;
  optional declarations/discount select; markup rendered literally (zero image
  elements/no alert); add/remove rows; keep-editing and explicit discard; desktop
  1280px and mobile 375px without horizontal overflow.
- Actual post-commit lost acknowledgement fixture: one create and one confirmation
  return synthetic 503s after their core commits. Browser recovered exactly one
  claim, retried the same confirmation receipt and retained one action/invoice
  version (case version 2). Both normal/fault preview DBs had zero API jobs and
  model-call journal rows. `tests/ui/serve_faults.py` is a test-only offline server,
  never imported/mounted by the real application.
- Browser review caught disappearing upload hashes, ambiguous historical draft
  wording and review boxes remaining checked after edits; all were corrected
  before the final full suite. Package wheel includes all UI resources, no test/
  runtime/private files. JPEG evidence/counts live only in ignored var/ui-preview.
- No live APIs, frozen evaluation workflows, user working DB changes, credentials,
  new dependencies, staging, commits or pushes. Native macOS and later complete
  UI/evaluation gates remain pending. Original PDFs still require manual viewing;
  no OCR, orphan-upload cleanup or exactly-once external I/O claim is added.


Final integrity checks: all 21 frozen hashes match and data/ content diff is empty;
no files staged. Lockfile/dependency specifications are unchanged. UI/source and
tracked whitespace checks pass. Two JPEG artifacts are valid under ignored var/.
Owned browser-test servers are stopped at handoff; restarting uses the documented
local command and preserved synthetic test databases. No commits/pushes.


User authorized the verified intake checkpoint commit/push and the next progress/
evidence chunk on 2026-11-16. Dataset-to-UI integration will be coordinated with
other teammates; visual redesign is deferred. See docs/TEAM_FOLLOWUPS.md. Final
checkpoint review preserves the previously verified code and checks the exact
staged snapshot, dependency exclusions and frozen hashes. No PR merge is implied.

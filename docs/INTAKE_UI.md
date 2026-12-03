# Claim input and validation UI (F-021)

Phase 4 Chunk 2 adds the local browser intake screen at `/`. It runs on the same
server as the F-020 API, using packaged HTML/CSS/JavaScript with no new dependency,
frontend build service, external assets, hosting or model integration.

## Start locally

Use synthetic information only. To keep the working database separate, PowerShell:

```powershell
$env:SQLITE_PATH = 'var/api-offline.sqlite3'
$env:UPLOAD_ROOT = 'var/api-offline-uploads'
uv run adjudicator serve --offline
```

Open `http://127.0.0.1:8000/`. On this Windows machine, where Application Control
blocks the original uv-managed launcher, use the existing signed-Python environment
after setting those same path variables:

```powershell
& '.\var\recovery-test-py313\Scripts\python.exe' -m adjudicator.cli serve --offline
```

macOS uses the standard `uv sync --locked` / `uv run adjudicator serve --offline`
commands. Native macOS verification is pending. The UI itself does not need Node.
Live startup still uses the operator's own ignored `.env` and course-managed
gpt-5-nano configuration; no key is requested, displayed or stored in the browser.
Opening or using this intake screen does not call the model or weather service.
See [API.md](API.md) before opening/migrating an existing working SQLite database.

## Intake flow

1. The app assigns a read-only case ID. Choose the incident date from the calendar,
   choose the hour, minute and AM/PM, and select the incident location's time zone. The app
   calculates the UTC offset on that date. If the local time occurred twice,
   choose its first or second occurrence. In offline mode, use the demo
   **Property address** suggestions. In live mode, start typing a US street address
   and choose one of the suggestions. Enter a synthetic narrative.
   The app uses the pinned server policy automatically. Optional declarations capture period, limit and deductible;
   omission remains unknown, distinct from a declared zero.
2. Choose one input mode. Structured entry submits stated invoice lines/totals.
   PDF mode uploads actual bytes, receives a case-scoped opaque artifact, then saves
   a case awaiting confirmation. The other input mode's values are not submitted.
3. Review PDF extraction diagnostics, original page/source lines and server-computed
   SHA-256, size and page count. Correct or complete the invoice fields; describe
   corrections/gaps and explicitly check the review box. Editing invoice values
   clears that box, requiring renewed review before confirmation.
4. Confirm once. The server creates an immutable confirmed invoice version. The
   editor becomes read-only, the original extraction is labeled historical, and
   current saved state/version remains visible. No investigation starts automatically.
5. Load saved claims through the paged list or exact ID. The URL fragment carries
   only the selected case reference. Refresh loads saved state without dispatch.

The synthetic example is an explicit editable template, not an evaluation case,
model output, policy decision or automatically submitted form. New-claim/example/
saved-case switches ask before discarding unsaved edits. A failed load never
replaces the current form. Structured/PDF mode cannot change after saving a case.

## Exact values and validation

In offline mode the browser resolves sample addresses (real public buildings within about
600 m of each point) to development weather
fixture coordinates. In live mode, after a short pause in typing (five characters
or more), the server asks [Photon](https://photon.komoot.io) (OpenStreetMap data)
for up to five US street addresses. Choose one with a click or the arrow keys
and Enter to use its coordinates. Changing the address clears
the match. In both modes, intake saves coordinates without the street address.
An unmatched address blocks intake until corrected. Saved claims use their
original coordinates. A saved location outside the demo catalog displays an
unavailable-address message.

The browser sends the existing offset-aware timestamp and IANA time zone to the
API. A new time starts at zero seconds. Previously saved timestamps retain their
original precision and offset. The time zone list comes from the browser's
supported IANA names, with common US options and UTC shown first. Saved names
remain visible when the browser's list uses a different spelling.

Money, quantities and fractional rates remain decimal strings in request payloads.
The browser does not calculate invoice totals, convert percentages, apply discounts
or silently round fields. It preserves stated arithmetic inconsistencies for the
existing deterministic investigation checks. Saved values use the backend Decimal
serialization; lexical formatting such as leading zeroes is not an audit record.

Use a dot without currency symbols, separators or exponents; money permits up to
two fractional digits, quantities/unit prices up to four, and the tax rate up to
six as a fraction from 0 to 1. Blank optional fields stay null; entered zero stays
zero. The UI checks common bounds, distinct line IDs, calendar dates and timezone
names; the backend remains authoritative, including timestamp/zone agreement.

Local validation and typed backend errors show a focused error summary with field
links and leave input intact. There is no raw exception/rejected-value echo. PDF
file name/size checks supplement the server's actual-byte/signature/encryption/page
checks. No OCR is added; image/low-text warnings remain explicit, and gaps require
manual completion and a note. Confirmation never clears stored security signals.

## Interrupted responses and duplicates

Buttons and editable fields lock while a mutation is pending. After an uncertain
save or case-ID conflict, the original attempted payload stays in page memory and
the form freezes until reconciliation or an explicit discard. “Check saved claim”
adopts only matching original values/declarations, comparing decimal meaning without
changing the form values. If the server proves no case exists, the same form can
retry. If another claim owns that ID, values remain editable so a new ID can be
chosen deliberately. There is no blind new-ID retry or duplicate-create loop.

PDF confirmation holds its exact payload/action ID across identical retries.
“Retry the same confirmation” explicitly resends that original approved payload,
letting the backend's recorded receipt resolve a lost acknowledgement. It does not
silently bind edits to a different saved version. Stale/conflicting confirmation
requires loading current state; server compare-and-swap/idempotency remain required.

Unsaved form/attempt contents stay in memory, not localStorage/sessionStorage.
Closing/reloading can lose unsubmitted edits, with a before-unload warning; saved
intake reloads from SQLite. Browser file selection is not restored after a refresh.
An upload acknowledged only on the server can leave a private orphan if its response
is lost before the browser learns its artifact ID; no orphan cleanup or exactly-once
upload claim is added. Raw uploads are never exposed as downloadable static files.

## Serving and privacy boundary

Only `/`, `/ui/styles.css`, `/ui/app.mjs` and `/ui/intake.mjs` map to literal packaged
resources. No runtime/repository directory is mounted. UI responses use a same-origin
script/style/connect CSP without inline/eval allowances, frame denial and no-referrer;
existing loopback/origin/body limits and no-store responses remain in force.
Untrusted values render through text nodes or input values, never HTML interpolation.
No third-party fonts, scripts, images or telemetry are fetched.

The case-detail envelope gains optional scoped `artifact: ArtifactReference` metadata
so a saved PDF's server-computed hash remains inspectable after refresh. It contains
no path, original filename or bytes. Existing clients keep their fields; no core
claim/confirmed-invoice schema or SQLite migration changes in this chunk.

## Verification and reproducible fault fixture

Verified locally: **1074 Python tests passed, two existing Windows symlink-privilege
skips and one existing Starlette/httpx deprecation warning in 111.01s**. This includes
the JavaScript test runner and payload-to-Pydantic/API integration. The explicit
Node suite has **37 passing checks**; focused UI/API tests have **40 passes**.
Node 18+ runs these optional development checks; two JS-dependent Python checks
skip when Node is absent, while the browser app needs no Node installation:

```text
node --test --test-reporter=tap tests/ui/intake.test.mjs
python -m pytest -q tests/test_ui.py
```

The native browser exercised structured save, wrong precision, server timezone
rejection, original-value preservation, PDF upload/extraction/edit/note/confirmation,
saved reload, declarations/discount select, conflicting case ID, literal HTML-like
text, multi-line add/remove, explicit discard/keep editing and desktop/mobile
breakpoints. Neither 1280px nor 375px testing showed horizontal overflow.

The optional test-only server `python tests/ui/serve_faults.py` runs on loopback
8766 with its own `var/ui-fault-preview` DB and generated synthetic PDF. It hides
the first successful case-save and confirmation acknowledgement behind a 503,
after their actual transactions commit. Browser reconciliation found exactly one
claim; repeated confirmation retained exactly one action/invoice version and case
version 2. Both normal and fault preview DBs had zero API jobs/model-call journals.
This fixture is never imported or mounted by the production application. Reuse an
existing fault DB as historical state; use a new isolated directory if a fresh
unconfirmed example is needed, rather than deleting working data.

The built wheel contains all five UI package resources/code files checked, and
excludes test/private/runtime files. Screenshots and synthetic verification counts
are ignored under `var/ui-preview/`. Owned QA servers are stopped after checks.
No live APIs, frozen core/attack workflows, real credentials or working DBs were
used. This is intake completion, not Phase 4 completion: progress/evidence,
investigation controls, triage review/resume UI and final evaluation follow later.

## Development-case picker (F-032)

The sidebar "Development case" select loads one of the 12 synthetic development
cases into the form with a fresh case ID (`DEV-NNN-` plus eight random hex
characters, so each load is a new case and run namespace with visible lineage).
PDF cases attach their invoice PDF to the file input; the user still uploads,
reviews the extraction and explicitly confirms. Nothing is saved until the normal
Save/Upload button. Core and attack cases are not offered. Verified in headless
Chrome: DEV-001 saved as Intake validated; DEV-002 reached Human confirmation
required; no console errors.

## Copy to new claim
Saved claims cannot be edited. **Copy to new claim** (top of the page, shown for
any saved claim) fills a new structured-entry claim with the saved story, incident
time, location, policy dates and amounts, and confirmed invoice under a new case
ID. Edit it, then save it as a separate claim. Unconfirmed PDF drafts are not copied.


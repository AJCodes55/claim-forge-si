# F-039 Incident date and time controls

Status — Implemented on `feature/phase4-incident-date-time`.
Rollback point — `e3dfc09`.
Plan reference — Phase 4B and FR01.

The claim form uses a native calendar, hour and minute selectors, AM/PM, and a
time zone dropdown. Browser time zone rules give the local time its offset
before submission. A skipped time produces a field error and a repeated time
requires an occurrence choice. Loaded examples and saved claims display their
local values and preserve the original timestamp precision.

The existing API validates the calculated timestamp for structured and PDF
claims. Node tests cover seasonal offsets, midnight, noon, a quarter-hour time
zone, and daylight-saving transitions. The API integration test verifies the
timestamp and time zone after saving and retrieving a claim.

Verification on macOS — 79 JavaScript tests passed. The full offline suite
passed with 1,317 tests and two existing skips. The dependency audit found no
known vulnerabilities. Chromium verified a skipped time, a repeated time,
save and reload of the selected occurrence, and the sample investigation
through human review. Browser writes used an isolated offline database.

Follow-up — Case ID is generated and read-only. The pinned server policy is
applied on save. The AM/PM dropdown offers AM and PM, with AM selected on a
blank claim and the saved period restored for loaded claims.
Checking a failed save can assign a replacement ID if the existing claim
has different values. The draft remains available for an explicit retry.
Eight focused tests passed. Chromium verified the blank form, saved policy,
and an explicit save after a simulated ID collision.

# F-024: Phase 4 integration and local release readiness

Status: AUTOMATED LOCAL CHECKPOINT VERIFIED; independent team/platform/live acceptance pending; user authorized commit/push after successful stress checks.
Branch: feature/phase4-integration-release
Base/rollback: a2f1540 (merged review PR #14, contains 8e38725).
Requirements: PLAN 4E-J. No new dependencies, public hosting, schema migration,
frozen benchmark execution, dataset importer or UI redesign.

Add repeatable real-server offline release smoke on a new isolated DB, including
static/UI contracts, bad input, duplicate start, saved recommendation, source/trace
exports, stale review, saved approval/restart/resume and cumulative accounting.
Document clean-clone startup, failure handling, reset by isolated test directory,
acceptance evidence, known issues, and honest remaining manual/live/macOS checks.
Preserve human approval and no-call recovery services. Test only synthetic fixtures.
Offline gate must not touch user DB/uploads/.env or send paid/source requests.
Use existing deeper failure/recovery tests as evidence, not fake confidence from
one happy path. User authorized commit/push after the final stress tests pass.

## Completed and verified (2026-11-16)

Added standard-library real-server smoke script, isolation/cleanup regression tests,
clean-checkout release/acceptance guide and current README links. No application,
API, UI, schema or dependency changes. Gate covers nine HTTP groups: literal UI/
privacy/origin boundaries, bad input, structured/start/idempotency/result, sharing,
actual server restart with saved approval, explicit cumulative child/resume/review,
real multipart PDF/confirmation, material invoice mismatch/queued cancellation and
missing replay weather ERROR without live fallback. Original invoice values and
parent results stay unchanged. Each run gets fresh ignored storage and a code-only
sample trace; key/profile/endpoint/storage pinned offline in child environment.

Two new tests pass: inherited synthetic live/operator paths are ignored and remain
unchanged; injected gate failure stops only its own child process and closes its
log. First gate assertions used incorrect header-case and status names, corrected
to existing contracts (case-insensitive CSP, arithmetic MISMATCH, missing replay
ERROR); these were gate expectation fixes, not product defects.

Full offline suite: **1081 passed, 2 existing Windows skips, 1 existing Starlette/
httpx warning in 161.01 s**. Latest test-generated PASS report:
var/release-checks/check-k4vj7grk/report.json and sample_trace.json (ignored).
All 21 frozen hashes match; no live/paid or benchmark workflows. No gate child
server remains; the existing user offline preview on 8765 is preserved. No staging,
commits or pushes. The application is unchanged from merged a2f1540.

## Acceptance limits and next work

Do not mark all Phase 4 platform/team acceptance complete: native macOS and a
second teammate following the clean-checkout guide still need their own records.
No live gpt-5-nano triage/grounding/latency/cost result is claimed. Frozen Phase 5
three-mode/security/recovery evaluation and final report/PPT/demo follow. Deferred
case-picker/design work remains a team task. See docs/RELEASE_READINESS.md.

## Final stress review and publication authorization

User asked to stress-test, fix gaps, and push if checks pass. Found/fixed two gate
issues: inherited proxy/redirect handling could move loopback probes, and health
JSON alone could borrow another server on a collided port. Requests now bypass
proxies/reject redirects; the owned CLI child records a unique private per-start
post-bind receipt before parent probes. No production app/CLI source change.

Four focused gate tests pass: inherited live/operator/broken-proxy isolation,
cleanup after failed assertion, collided-port ownership without touching the
existing service, and no redirect follow. Three simultaneous nine-group gates
passed with distinct report/trace storage: check-tk9x1j_k, check-2bmsymce and
check-979qrgwc under ignored var/release-checks. Full post-fix regression result is
recorded below when complete. Publication is conditional on that result; do not
merge a PR without separate authorization. macOS/team/live checks remain pending.

## Final publication check (2026-11-16)

Post-hardening full offline suite: **1083 passed, 2 existing Windows skips, 1 existing
Starlette/httpx warning in 159.26 seconds**. All four targeted gate tests and all
three concurrent nine-group gates passed. No owned gate child processes remain;
21 frozen hashes match. User authorized commit/push after these checks; PR merge
still requires separate authorization. Include QA/planning docs, exclude .env and
private runtime artifacts. Native macOS/independent teammate/live evaluation remain
explicitly pending; no product code/dependency change or paid workflow run.

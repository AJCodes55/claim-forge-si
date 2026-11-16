# F-023: saved human review, bounded resume and recovery UI

Status: IMPLEMENTED AND VERIFIED; user authorized checkpoint commit/push after final gap review.
Branch: feature/phase4-review-resume-ui
Base/rollback: efd1c2a (merged PR #13, contains 173e211).
Scope: PLAN 4D and core failure/restart controls in 4E/4G; existing review,
continuation, resume and recovery services remain authoritative. No dependency,
DB migration, live/paid calls, dataset import or UI redesign.

Implement valid-current-state review with reviewer identity/explicit confirmation,
accept, reasoned override and bounded named/context-only follow-up selection.
Persist approval separately from explicit resume. Read saved continuation lineage
on reload; never automatically resume. Exact request identity survives unknown
responses for explicit retry; version/run checks guard stale confirmations.
Recovery closes interrupted/expired execution to review without redispatching.
Shared mutation locking protects intake/progress navigation. Historical runs remain
read-only; counters and unknown reservations are preserved. Sanitize displayed
text, retain error/dirty state and show recorded human review independently.

Verify pure UI contract/gates and race/retry tests, offline HTTP review-to-child,
recovery and rejection flows, real-browser controls/reload/lost acknowledgements,
full offline regressions and package/source/frozen-file checks. Keep .env private.
User approved checkpoint commit/push after reviewing the completed chunk.

## Verification evidence (2026-11-16)

Full offline suite: 1079 passed, 2 existing Windows symlink skips, 1 existing
Starlette/httpx compatibility warning in 175.42 seconds. 15 review Node checks,
21 progress and 37 intake checks run within it. An initially malformed new asset
test tuple failed, was corrected and the complete suite rerun successfully.

Real browser: accept, mandatory override reason, literal markup-looking reason,
queued approval reload without dispatch, lost review/resume/recovery responses
retried unchanged, controlled child resume under cumulative limits, historical
read-only parent and child navigation, stale competing reviewer rejection and
actual failed workflow recovery without replay. Database inspection: one accept
receipt, one approved child job, two original (non-inherited) model dispatches in
parent/child; one failed case model call stays INTERRUPTED_UNKNOWN after recovery.
375px and 1280px layout checks; no captured browser warnings/errors. Screenshot
var/review-preview/review-completed.jpg is ignored. Wheel includes both new modules;
21 frozen hashes match and no benchmark workflows/live calls were run.

## Handoff and limits

Operating details: docs/REVIEW_UI.md. No dependencies, API/schema or DB changes.
Temporary QA server is stopped after verification; user preview refreshed on 8765.
Native macOS and live gpt-5-nano quality/latency/cost remain unverified. The next
chunk is Phase 4 end-to-end integration/release readiness; importer/design remain
teammate follow-ups. User authorized this checkpoint commit/push after the final checks.

## Final gap review (2026-11-16)

Found and fixed two UI lifetime issues: editing now immediately refreshes discard
controls; a changed saved case/run/version closes an obsolete confirmation with
an explanation rather than leaving a confirm button with no prepared action.
The same scope predicate guards submission. Read-only polling alone keeps a valid
confirmation. Added direct renderer-event tests with a minimal DOM double (no new
dependency), alongside state/race/retry tests: 15 review checks pass. Real browser
verified immediate discard/reset and refreshed completed state; no console errors.
Scoped dialog dismissal is covered by renderer tests for review and recovery.
Proof stays ignored: var/review-gap-preview/draft-controls.jpg. No live calls,
commits or pushes; user approval remains required for this checkpoint.

Final post-fix full offline rerun: **1079 passed, 2 existing skips, 1 existing warning in 194.17 s**. Reviewed wheel matches source; local preview healthy and 21 frozen hashes unchanged. No files staged, committed or pushed.

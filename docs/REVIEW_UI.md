# Saved human review, continuation and recovery UI (F-023)

Base: merged progress PR #13 / efd1c2a. Branch:
feature/phase4-review-resume-ui. Completed checkpoint; user authorized commit/push after final gap review.
No dependency, API/schema, DB migration, dataset importer or design redesign.

## Operator path

Start the local application as in API.md. Offline uses fake-model and REPLAYED;
only synthetic inputs are supported for these checks. Live mode uses the existing
course-managed gpt-5-nano and each user's ignored .env; none is exposed or copied.
Save/confirm intake, explicitly investigate, then scroll to Review & continuation.

At the current saved review gate, enter a reviewer ID, choose a decision and
confirm that you inspected the saved recommendation/evidence/limitations. Inspect
the exact case/version/run and action summary in the confirmation dialog; Go back
is the default. Accept records the recommendation as human triage. Override needs
one of the three finite outcomes plus a 5–1,000-character reason. Neither is a
coverage approval/payment/fraud determination. Original results remain unchanged.

Request more evidence needs a question and known remaining allowance without
pending calls/security signals. The bounded plan is either server-derived from
saved gaps (omitted check list), selected unsatisfied named checks, or context-only
([]). Satisfied checks cannot be selected. Human text is untrusted context, not tool
instructions or new invoice/declarations. Server preflight remains authoritative;
client availability does not prove private receipt/source integrity.

Approval saves a separate QUEUED parent/child lineage and changes the case state,
but dispatches nothing. Refresh/reload reads it without resuming. Inspect the saved
plan, supply optional new context (mandatory for context-only), confirm original
remaining limits, inspect the confirmation, then explicitly resume. A completed
child remains available alongside the immutable parent. Counters are cumulative,
including inherited audit rows; those copied rows are not additional dispatches.

Expired/failed current execution offers explicit recovery. The server's own clock
and saved lease control eligibility; browser time cannot steal a live worker.
Recovery returns to review without model/source I/O, retains pending reservations
as unknown usage and blocks further automation if the allowance cannot be proven.
A saved queued human approval can also be cancelled before any dispatch.

## Error, draft and sharing boundaries

Unknown review/resume/recovery replies retain the identical original body, action
ID, timestamp, context and version for explicit retry. They never generate a new
replacement automatically, even if the case advances. Mutations lock navigation
and other actions; the backend independently enforces idempotency/CAS. Requests
that are definitively rejected require inspecting refreshed state.

Review/context drafts stay in memory. Leaving asks before discarding them. Changed
saved state while editing makes the old draft stale/disabled until explicitly
discarded. Historical runs show human records but cannot receive a new review or
cancel current work. Lost transient retry references after a full reload do not
restart work: saved approval/jobs/results are inspected instead.

Reviewer ID is a local audit label, not authentication or a multi-user permission
system. Text uses DOM text nodes; no HTML rendering or browser claim persistence.
Shared evidence/traces retain existing masking/code-only boundaries. Raw operator
review reasons stay private; do not treat the UI as a public export.

## Verification

15 Node human-action checks cover current-version gates, decision-specific fields,
finite checks, unknown/exhausted/safety allowances, lineage, explicit context-only
resume, live-lease recovery gating, 50-click duplicate submission, stale confirmation,
identical unknown review/resume/recovery retries and reload without dispatch. Existing
37 intake and 21 progress checks also remain in the offline regression suite.

Real browser on the isolated offline helper: accept, rejected short override reason,
reasoned override containing markup-looking text rendered literally, approval/reload
without calls, lost review/resume acknowledgements with same-action retries, one
approved child and cumulative two actual model dispatches/one replan, historical
read-only parent and saved child navigation. Competing reviewer tabs save one review;
stale second confirmation rejects without overwriting the first. Actual injected
model failure recovers with lost acknowledgement retry, retains one unknown model
call and blocks further automation. No live/paid model or frozen workflow runs.
375px mobile and 1280px desktop have no document overflow in checked views; no
captured browser warnings/errors. Ignored screenshot: var/review-preview/review-completed.jpg.

Helper: python tests/ui/serve_review.py --lost-acks (loopback, separate var DB,
synthetic ClaimInput fixture, known fake usage, controlled failure). Never imported
by the app. Wheel includes all eight literal assets. Frozen hashes unchanged.
Full offline suite: 1079 passed, 2 existing Windows skips, 1 existing compatibility
warning in 175.42 seconds.
Native macOS and live-model accuracy/latency/cost remain unverified here.

Next: Phase 4 integration/release gate, deferred teammate case-picker/UI polish,
then frozen Phase 5 comparison/security/resource evaluation and final deliverables.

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

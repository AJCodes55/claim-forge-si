# F-026: shared preparation and development-only comparison runner

Status: VERIFIED CHECKPOINT; user approved commit/push after targeted stress review.
Branch: feature/phase5-evaluation-runner
Base/rollback: f63ffa9 (merged protocol PR #16, contains d842ad7).
Scope: safe shared sealed preparation across isolated mode DB snapshots; nullable
policy-period facts that remain unresolved without inventing dates; development-only
fake-model execution and auditable per-task results/blockers. No live client or
core/attack execution, new dependencies or destructive reset. No automatic PDF
confirmation from grader answers. macOS remains deferred.

Validate shared packet source/policy/input binding before client creation, preserve
original two-preparation-operation charge and allocated active time per mode, keep
all mutable states isolated and parent intake snapshot unchanged. Old complete-date
payloads remain valid; existing DB data isn't migrated or rewritten. Test typed
partial declarations, M2 and check gates, tampered/stale preparation receipts,
source/policy drift, namespace isolation, fail-closed skips and dry-run accounting.
Record decisions/rollback and verified limits before user checkpoint review.


Verification: full offline suite 1120 passed, two existing Windows skips and one
existing Starlette/httpx warning, 147.45 s. Shared preparation tests cover exact
packet reuse, independent mode state, four receipt tamper fields, source/policy
changes, exhausted allocation and forged period satisfaction. Runner tests cover
all development modes, PDF blocking, holdout rejection, post-verification artifact
drift and unsupported live flags. API/UI accept partial dates without losing
money facts. Browser saved synthetic partial declarations and reached human review
with period unresolved / deductible satisfied, no console errors/warnings.
Development dry run: 36 planned, 30 saved review, six blocked PDF tasks, zero failed.
Fake wiring only; no live/paid or frozen workflow execution. macOS still deferred.
No commits/pushes. Actual PDF review, quota, frozen/live executor and final protocol
freeze remain the next prerequisites; reporting/grading follow actual evaluation.

Final source-pinned development check: var/evaluation/protocol-x5a6u1qf ->
var/evaluation/dry-run-71qv88o5/report.json: 36 planned, 30 saved review, six PDF
blockers, zero failures. This final run is fake-model/replayed and quality_metrics
is false. All 21 frozen source hashes match FREEZE.json. Built wheel contains the
new preparation module and optional-date UI; no private environment/runtime files.
Browser proof is ignored var/runner-ui-preview/partial-dates.jpg. The isolated QA
server is stopped after verification; no user server or database is deleted.

F-026 targeted stress review (2026-11-16): fresh fetch confirms origin/main remains
f63ffa9 and this branch contains it. Added five regression cases for preparation
failure, one failed mode without replay/drop, post-result source integrity failure,
process-bound receipt rejection and source drift between initial validation and
transactional transition. All 23 shared-preparation/runner tests passed (46.01 s,
one existing Starlette/httpx warning). Failures retain every task in denominators,
mark the session FAILED, and omit raw failure prose. Transition drift rolls back
without an evidence run or model dispatch. No application change was needed.
Prior full suite remains 1120 passed / two existing Windows skips; five new tests
passed in this targeted run, not a newly claimed full-suite run. No live/frozen
workflow calls, dependency changes, commits or pushes. PDF/quota/live executor and
macOS limitations remain unchanged.

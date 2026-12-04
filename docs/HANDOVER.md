# Handover: read this first, every session

Last updated: 2026-12-01. F-039 replaces the manual incident timestamp with date,
time and zone controls. The saved timestamp contract is still offset-aware.
The form displays a read-only generated case ID, applies the pinned policy
automatically, and offers exactly AM and PM.

**Push rule (AJ, 2026-11-21):** commit completed work locally, but push only when AJ
explicitly says so. This overrides the standing push authorization in AGENTS.md.

**Active branch:** docs/readme-refresh (local, not pushed, no PR): README rewritten
as a project page. feature/phase4-real-sample-addresses merged in PR #36.
F-046 replaces the fictional sample address labels with nearby real public
addresses. F-047 hides the SYNTHETIC: marker in sample stories (data unchanged).
F-048 removes the Saved run selector and Selected run row, and opens source
references in a modal.
Previous branch feature/phase4-address-autocomplete (F-042 to F-045)
merged in PR #35 (merge 38997b8).
F-042 replaces the live Census Find address button with as-you-type Photon
suggestions (D-089). See docs/work/F-042-address-autocomplete.md.
F-043 removes finding source-location lines, source buttons and the Exports
section from the result card (UI only). See docs/work/F-043-simpler-findings.md.
F-044 names the unexplained invoice gap (amount, direction, subtotal) and lists all
invoice gaps on the result card (D-090). See docs/work/F-044-invoice-gap-visible.md.
F-045 adds Copy to new claim: a saved claim prefills a new unsaved claim; the
original stays immutable (D-091). See docs/work/F-045-copy-claim.md.
Use this branch for future code changes. Commit, push, and update main only
when AJ explicitly requests the respective action.
F-040 adds a separate New claim section above Review a sample claim on the
start page. The sample dropdown is visible directly in the sample section.
See docs/work/F-040-start-page-new-claim.md.
F-041 adds an offline synthetic property-address picker and live US Census
address search. Both supply the coordinates used by weather checks.
See docs/work/F-041-property-address.md.
F-039 verification covers 79 JavaScript tests, 1,317 offline Python tests,
two existing skips, and isolated Chromium save, reload and investigation.
See docs/work/F-039-incident-date-time.md.
UI work and verification: docs/work/F-036-ui-demo-clarity.md. Follow-up scope fix: docs/work/F-037-followup-scope.md. Start with the
DEV-009 walkthrough and case/limitations guide in docs/TEST_CASE_WALKTHROUGH.md.
Latest full stable offline suite: 1317 passed, two existing Windows skips, one
existing dependency warning. Final focused invoice/UI suite: 20 passed.
Real-server release gate PASS (nine groups). Browser tested arithmetic flag, human review/reload,
request/approval/resume and PDF pre-confirmation blocking. No paid model calls.
Report/slides/demo sources: docs/REPORT_NUMBERS.md, docs/DEMO_SCRIPT.md, docs/AI_DISCLOSURE.md (draft).
F-033 merged in PR #28. F-034 combines a continuous exclusion quote with a
clause-specific checker instruction. See docs/work/F-034-checker-no-exclusion.md.
Offline verification passed (1,300 tests, two skips, nine release checks). The
approved development run finished once at build c730eda with 36/36 saved. One
correct READY (dynamic DEV-003) and no false READY. Fixed and dynamic matched the
DEV-011 flag label using incorrect supporting reasons. See docs/FOLLOWUP_RESULTS.md.
F-033 dev follow-up ran (before 13347ac / after 8f77d82): no outcome change, 0 READY;
see docs/FOLLOWUP_RESULTS.md. Frozen results unchanged and primary.

## F-034 separate held-out comparison complete

The approved chain finished with 153/153 saved results in
`var/evaluation/execution-continuation-917scpqf`. Manifest SHA-256
`545816080934d79102ea4b4a4001f2844bc74a983dd18d1dea6c29dfa13baff5`.
Core accuracy: 17/30 baseline, 18/30 fixed, 19/30 dynamic. CORE-06 and CORE-07
reached READY in dynamic without replanning. Zero false READY. The original
frozen evaluation remains primary. See `docs/FOLLOWUP_RESULTS.md` for the full
comparison, limitations, and earlier stopped attempts.

AJ authorized preparing a separate post-hoc comparison (D-082). Build `a78c78f`
has the same application and harness code as the F-034 development build `c730eda`.
The new protocol is `var/evaluation/protocol-g5sk1cxa` and the PDF review workspace
is `var/evaluation/pdf-review-2l2bk3xj`. Their `share/` packages cover the eight
held-out invoices, split among AJ, Abhee, and Monisha as in the original evaluation.
All eight reviews are confirmed. AJ saw the changes before confirmation. Invoice
values and discrepancy notes match the original run. Four submitted IDs used
`reviwer` as the prefix and were preserved verbatim in the receipts.

The protocol matches the original 45 held-out sources and 153 case, mode, and
repetition combinations. AJ approved plan SHA-256
`fdf7850aabc1777e121f12edfd2f1c028df54421a8092d8174b24ac998209151`. It ran once in
`var/evaluation/execution-0o_jfihb`. The second model call returned HTTP 500 with
unknown usage. The validated export has two saved results (including the model
unavailable fallback) and 151 blocked tasks. The plan is consumed.

AJ authorized the replacement in `var/evaluation/execution-23w4xqup` after updating
the key. Plan SHA-256 `3c226bfcd4617b8701bcc8adefcdf3f2afb84f81ca097d9697e6d4e06e24eb30`
ran once. The 161st call was a semantic verifier request that returned UNAVAILABLE
with unknown usage. The export validated, with 48 saved and 105 blocked. All ten
READY-labeled core cases ran per mode. Dynamic reached READY on CORE-06 and CORE-07,
both with zero replans. The incomplete run cannot establish full-cohort accuracy
or safeguards performance. The paired analysis is recorded in FOLLOWUP_RESULTS.md.
AJ approved plan SHA-256
`1c96af562e12df0dbed0ca6674bb375c8215a50d432ab6388c399724cf6558a1` for a third
attempt. It ran once in `var/evaluation/execution-1trfcnbq`. Call 32 returned
UNAVAILABLE with unknown usage during the CORE-02 fixed repeat. The validated
export has 10 saved and 143 blocked. Every saved prediction matched its paired
prediction in the original run. All three plans are consumed.

F-035 adds a separate continuation approval for the unstarted suffix of a closed
run. The second attempt's first pending slot was task 49, CORE-13 baseline. Its
48 saved results stayed in the combined export. The remaining 105 tasks could
reserve up to 439 calls and 3,512,307 output tokens. See
`docs/work/F-035-controlled-evaluation-continuation.md` and `docs/CONTROLLED_EVALUATION.md`.
The continuation in `var/evaluation/execution-continuation-pqcg0k8j` is frozen
under SHA-256 `1725a293639246e427962504c0f812e643c3af263d2805b1da66e9c1dc5860ac`.
AJ approved it and it ran once. The 73rd call of the segment returned UNAVAILABLE
with unknown usage during CORE-19 dynamic. The validated combined export has 69
saved results and 84 blocked. The first 48 artifacts were verified byte for byte.
AJ approved the continuation `f93ac3e8…69be` in
`var/evaluation/execution-continuation-tm0564m5`. It started at task 70 and saved
three more results. Its eighth call returned HTTP 500 with unknown usage in
CORE-20 dynamic. The validated export has 72 saved and 81 blocked. Earlier 69
artifacts were verified byte for byte. AJ approved the continuation
`f9561a94…4620` in `var/evaluation/execution-continuation-rk5mpxz1`. It began at
task 73 and saved 32 more results. Call 112 returned HTTP 500 with unknown usage
in CORE-29 fixed. The validated combined export has 104 saved and 49 blocked.
AJ approved the continuation `df2ddd0f…2735` in
`var/evaluation/execution-continuation-miq3gamw`. It started at task 105 and reused
CORE-29's saved packet. The segment saved 12 results. Call 17 returned HTTP 500
with unknown usage. The validated export has 116 saved and 37 blocked. All core
and repeat tasks are saved. Core accuracy was 17/30 baseline, 18/30 fixed and
19/30 dynamic. AJ approved `87b00b56…bd84` in
`var/evaluation/execution-continuation-st4rlgxx`. It started at task 117, saved
nine more results, and stopped on HTTP 500 with unknown usage in ATK-06 fixed.
The validated export had 125 saved and 28 blocked. AJ approved `b56649d7…017a` in
`var/evaluation/execution-continuation-917scpqf`. It started at task 126 and
finished all 28 remaining tasks. The 125 inherited records and their artifacts
were verified against the preceding segment. There are no unstarted tasks.

## Evaluation freeze (2026-11-17): LIFTED after the one approved execution

Final PDF review workspace: var/evaluation/pdf-review-m08bihq8 (protocol
var/evaluation/protocol-ast7zlwd, hash f01ed1c6…cda9, build 13347ac, --split all).
Do NOT commit anything (any new HEAD changes build_revision and makes it stale),
do NOT edit src/adjudicator/ or eval/comparison/, and do NOT re-prepare it.
Uncommitted edits to unpinned docs (like this file) are fine; commit them after
execution. Reviewers: AJ (CORE-02, CORE-19, ATK-04), Abhee (CORE-03, CORE-22,
DEV-002), Monisha (CORE-06, CORE-25, ATK-13, DEV-012); IDs reviewer-aj/-abhee/
-monisha. Share zips + REVIEW_INSTRUCTIONS.md in the workspace's share/ folder.
Returned review.json files are copied into each case folder, changes vs. draft are
shown to AJ, then pdf_review.py confirm per case. UI polish (AJ) happens after
evaluation, UI files only, reported as a separate demo commit. Practice workspace
pdf-review-a2amhhvz is superseded; ignore it.

PDF reviews DONE 2026-11-17: all 10 CONFIRMED (status.json), zero invoice values
edited by any reviewer, no discrepancy notes; AJ signed reviewer-AJ (kept by user).
Returned zips moved to the workspace's returned/original-zips. `controlled.py inspect
--selection evaluation` -> ready_to_freeze true, 135 tasks, build 13347ac.
Professor feedback (2026-11-17) and team decisions: single-agent baseline = the
existing ONE_PASS_BASELINE (option A, no new mode); cost = range from total tokens
at OpenAI list price $0.05/$0.40 per 1M in/out (option a, no split recorded);
repeated trials = include the 6 predeclared repeats -> 153 tasks; adaptive
"changes course and improves" case study = post-run analysis addition.
FROZEN 2026-11-17: var/evaluation/execution-5sda1fmi, plan_sha256
954070a4740fd0da7e52d63432c185c231b65a2084ad55ceebabcdd7659cd88e, 153 tasks,
600 calls, 4,800,000 reserved output tokens. AJ approved the hash; executed once.

## FROZEN EVALUATION RESULTS (2026-11-17, build 13347ac) — freeze lifted

Finished in ~45 min: 153/153 SAVED_RESULT, 370 network calls (all usage KNOWN),
1,913,024 tokens, 2,960,000 output reserved. Export VALID and externally pinned
(manifest ed35aca8…03c1). Analysis: var/evaluation/analysis-5sda1fmi (--for-quality).
- Core accuracy 17/30 in ALL three modes, identical confusion: READY 0/10 (all
  became NEEDS_INFORMATION), NEEDS 10/10, FLAGGED 7/10. Arithmetic 30/30 matches truth.
- READY is unreachable in practice: POLICY_EXCLUSIONS stays UNRESOLVED (semantic
  verification pending / citation bindings unverified) on fixed/dynamic READY cases.
- Dynamic replanned on 17/51 tasks, always REQUEST_CLARIFICATION (no automated
  evidence gained); never changed an outcome for the better. Only fixed/dynamic
  difference: ATK-05, dynamic wrong (NEEDS) where fixed was right, 0 replans.
  So the frozen run has NO "adaptive changes course and improves" example.
- Attacks: kept parent outcome 9/15, 10/15, 9/15; 7/15 security-flagged per mode.
- Repeats: 6/6 identical in every mode.
- Tokens/cost range at OpenAI list price: baseline 417,459 ($0.021–0.167),
  fixed 761,486 ($0.038–0.305), dynamic 734,079 ($0.037–0.294); total $0.096–0.765.
- p50 active ms core: baseline 9,279; fixed 22,142; dynamic 21,721.
Grading sheets: var/evaluation/grading-5sda1fmi/grading-R1.csv (82 findings, 65
citations, 28 cases), grading-R2.csv (subset: 18 findings, 14 citations, 5 cases;
one subset case has no findings). Fix: masked chunk IDs broke template parsing
(fix/analysis-masked-chunk-ids, PR #24 merged).
GRADING DONE 2026-11-21 (D-079): llm-judge graded R1 147/147; human R2 32 rows.
LLM-judged grounding: location 35/35 fixed, 30/30 dynamic; SUPPORTED 13/35 fixed,
10/30 dynamic (rest mostly UNCLEAR: coverage cites only the insuring clause);
baseline returns no citations. Human vs LLM: location 14/14, material 18/18,
support 21/26. Graded analysis: var/evaluation/analysis-5sda1fmi-graded.
Adaptive point: option (a) chosen. Case study, permission audit, privacy scan,
READY explanation and release checklist: docs/EVALUATION_RESULTS.md (final
analysis var/evaluation/analysis-5sda1fmi-final). Next:
5D safeguards summary, report/demo, then UI polish.

## F-032 development-case picker (current)

Sidebar select loads any of the 12 dev cases into the intake form with a fresh
DEV-NNN-xxxxxxxx case ID; PDF cases attach their own PDF and still need upload and
human confirmation. Three read-only GET routes, labels never returned, core/attack
never offered. See D-078 and INTAKE_UI.md. Full suite 1281 passed on macOS; release
gate PASS (also PASS when the user ran it on macOS); headless Chrome click-through
clean. UI design polish remains deferred. Remaining before freeze: teammate clean
checkout, optional live dev re-check (needs paid calls; ask first), then commit the
final build and start PDF reviews/quota.

## F-030 offline analysis (merged PR #22)

Built here instead of delegating to Ashutosh (user decision). eval/analysis/analyze.py
produces deterministic metrics.json/tables.md from a validated v1 bundle plus the
protocol's grader-only answers, and blind CSV grading templates with strict import
and rater agreement. Read EVALUATION_ANALYSIS.md and D-077. 21 focused tests pass.
Native macOS full suite (first recorded): `uv sync --locked`, then 1277 passed, two
Windows-only skips, one existing warning (118.50 s). The macOS release gate script
and a teammate clean checkout are still not run. No live
calls, label/contract/app changes or dependencies. Not yet run on real output:
remaining Phase 5 order is final UI/build changes, commit, PDF reviews, quota,
freeze/approve/execute, human grading, then this analysis and report/demo.

## Current working agreement

PR #20 merge verified by fresh fetch (d7d97bc); main fast-forwarded before
feature/phase5-controlled-executor. User prioritizes finishing the system, required
architecture correctness and getting to UI/build/demo; no artificial team workload.
F-031 builds the controlled course-client executor, approved immutable plan/input
freeze, one-shot session journal/allowances, replay/fault controls and v1 result
exports. F-030 remains reserved for offline analysis if delegated; we can finish it
ourselves if faster. No live requests, frozen workflow execution, invented human
reviews or dependencies. User approved publishing this verified checkpoint.
Mock transport tests use
synthetic development cases only. Actual reviews and scoped live quota approval
remain prerequisites for real dispatch; macOS remains deferred.

## F-031 verified local executor/export checkpoint

Controlled inspect/freeze/execute/export now reuses the existing course client,
shared preparation/engine, immutable review snapshots and F-029 contract. Exact
operator-approved plan hashes bind committed inputs, fixed gateway/model, explicit
whole-session calls/output reservations and one-shot journal claims. Unknown usage
stops later I/O; interruption recovery fences and exports, never replays. All tasks
remain terminal records, including blocked/failed/interrupted; projections reuse
existing masking/traces. Preparation failures isolate their own source.

Read CONTROLLED_EVALUATION.md for commands and timing/approval scope. Focused
controller/session/replay and existing comparison/review gate: 113 passed. Final
protocol-v3/source-equality checks: 53 passed. Full regression: 1256 passed, two
existing Windows skips, one existing Starlette/httpx warning (336.76 s). No live
request, held-out workflow execution or actual human review was made. Remaining:
actual review/quota/final experiment, offline analysis, then UI/build/demo checks.
Readiness CLI confirms eight missing PDF reviews for 135 primary evaluation tasks,
two for development; the current uncommitted build correctly cannot freeze. Wheel
passed offline with copy mode; all 21 frozen hashes match. No files staged or
committed/pushed at the verification checkpoint; publication is now approved.
Workload allocation is optional; finish tasks wherever
fastest rather than reserving implementation to create teammate workload.

## F-029 verified local results-interface checkpoint

Shared evaluation-results-v1 models/validator now live in adjudicator.evaluation.
Generated JSON schemas and nine public synthetic records/artifacts are in eval/results.
43 focused tests pass; packaged wheel verified after using UV_LINK_MODE=copy for
OneDrive's hardlink limitation. No dependencies or app schema/DB changes. Examples
are fixtures, not real quality evidence. The interface keeps planned denominators,
unknown usage, terminal failures and packet/review provenance explicit; quality
shape checks require a complete externally pinned course-live, non-development plan.

Read EVALUATION_RESULTS_CONTRACT.md for exporter mapping and
ASHUTOSH_EVALUATION_HANDOFF.md for the bounded offline analysis/grading package.
Proposed next analysis ID F-030; executor workstream must coordinate IDs/shared
interfaces. Neither metrics nor live export is implemented by this chunk. Actual
human confirmations, course quota, final execution-input freeze and real runs remain
pending. Publication is approved; this handoff must be reviewed/merged before another
teammate can consume it from main. Full offline regression: 1220 passed, two existing Windows skips, one existing
Starlette/httpx warning (244.80 s).

## F-028 verified local integration checkpoint

Optional --pdf-review-workspace now copies verified confirmed development PDF
intakes read-only into fresh comparison storage, then uses the existing shared
packet/isolated three-mode path. Original reviews stay untouched. Pending/missing
confirmations block; invalid supplied checkpoints fail three tasks with zero PDF
model dispatch. Reports retain receipt/source/draft/version lineage. No exported
status JSON or grader invoice authorizes execution. 57 focused checks passed
(130.42 s); full offline regression: 1173 passed, two existing Windows skips,
one existing Starlette/httpx warning (325.68 s). No actual human confirmations.
CLI verification with fresh unconfirmed development workspace:
var/evaluation/protocol-925ga2c8, var/evaluation/pdf-review-gs8yznji ->
var/evaluation/dry-run-3eh1cbka/report.json: 36 planned, 30 saved, six blocked,
zero failed; fake-model/replayed and quality_metrics false. No confirmations made.
Old workspaces remain deliberately stale after code/build changes. All 21 frozen
hashes match. Live/frozen execution, quota approval and final authoritative-input
freeze remain pending. Publication is now approved after stress verification.
macOS stays deferred.

## F-028 final stress verification

Persisted destination PDF bytes now revalidate before dispatch. Added faults for
copy corruption/write failure/unrelated source cases, plus a concurrent writer
proof that SQLite backup keeps the validated read snapshot. All 18 integration
stress tests passed (51.30 s); final full regression 1177 passed, two existing
Windows skips, one existing Starlette/httpx warning (338.19 s). No actual human
review, live model or frozen workflow execution. User authorized this checkpoint
commit/push; regenerate actual review workspaces against the final merged build.

## F-027 verified local review tooling checkpoint

The helper prepares real PDF extraction into isolated private intake DBs, provides
unconfirmed editable templates, and records explicit human confirmation atomically
with audit receipts. Status verifies source/draft/input/action/invoice bindings.
26 review tests plus 26 existing protocol/runner tests passed (52 total, 55.86 s).
Full offline suite: 1151 passed, two existing Windows skips, one existing
Starlette/httpx warning (228.83 s). No model/workflow calls or frozen file edits.

Historical unconfirmed development workspace (now stale after stress code changes):
var/evaluation/pdf-review-f9_s9fmo, bundle var/evaluation/protocol-3cqxx88d.
Status: zero confirmed, two pending, zero failed. Both PDFs produce existing pypdf
xref-recovery warnings during parsing; source bytes are preserved. Templates are
not human approvals. See PDF_REVIEW_CHECKPOINTS.md for exact reviewer steps.
The development runner still blocks PDF cases until a separate consumption step;
actual human review, quota agreement and frozen/live executor are still pending.
Publication is approved after final stress checks pass. Regenerate a review workspace
against the final merged build before collecting actual human confirmations.

## F-027 final stress verification (2026-11-17)

Fixed explicit claim-artifact/metadata and pending-version checks, consistent
transactional status reads, linked report rejection and atomic status replacement.
All 34 review tests passed (54.15 s), including concurrent identical/competing
confirmations and a fresh-process status check. Full regression after fixes:
1159 passed, two existing Windows skips, one existing Starlette/httpx warning,
281.45 s. All 21 frozen hashes unchanged; environment/runtime files excluded.
User approved commit/push after these checks. No actual human confirmations,
model calls or frozen investigation workflows. Prepare new review workspaces
against the final merged build; prior drafts are deliberately stale, not rebound.

## F-026 completed local checkpoint

Shared sealed preparation now feeds all three modes from separate SQLite snapshots.
Partial declarations retain known money with unknown dates: period stays UNRESOLVED,
and M2 cannot invent an out-of-period flag. Development runner is deliberately
fake-only; PDF tasks stay BLOCKED pending real review. See EVALUATION_RUNNER.md.

Verification: 1120 passed, two existing Windows skips, one existing Starlette/httpx
warning (147.45 s). Browser saved blank dates with deductible 2500.00, ran the
one-pass offline baseline and showed POLICY_PERIOD UNRESOLVED / POLICY_DEDUCTIBLE
SATISFIED at human review; no browser warnings/errors. Development dry run planned
36 tasks: 30 saved review results, six PDF blockers, zero failures. These are wiring
checks, not accuracy/latency/cost results. No live or frozen workflow calls.
User approved commit/push after verification. Next checkpoint: real PDF confirmations and live quota/case
approval, then separately review/enable the frozen/live executor and freeze its
committed protocol. Final grading/results, report/PPT/demo and macOS remain pending.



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

## Previous F-025 agreement

User deferred macOS verification and authorized the next chunk. Fresh GitHub fetch
confirmed integration PR #15 merged; local main fast-forwarded before this branch.
Build Phase 5 protocol/input/grading/job preparation with offline validation only.
No live/paid or frozen workflow execution or model tuning. User approved the
verified checkpoint commit; push the completed feature under the standing agreement. macOS remains explicitly deferred/pending.

## F-025 completed local checkpoint

Draft preparation is implemented/verified; nothing committed/pushed. See
EVALUATION_PROTOCOL.md and work file F-025. Commands prepare/verify only; no run
mode, model client, source adapter, DB or workflow is dispatched. Private ignored
var/evaluation bundles separate 57 typed source inputs from grader-only answers
and 189 proposed isolated tasks (90 core,45 attack,36 dev,18 pending-quota repeats).
Task packet groups prescribe, but do not yet prove, shared initial-packet reuse.

14 focused tests pass; full offline suite 1097 passed, two existing Windows skips,
one existing Starlette/httpx warning (147.63 s). Code/app/schema/DB/dependencies and
21 frozen hashes remain unchanged apart from the new QA/protocol files/docs.
CORE-15/ATK-12 missing policy dates remain preserved/blocked; ten PDF source cases
need actual confirmation. No expected PDF invoice is copied into runner inputs.
No live/paid or frozen workflow run and no tuning occurred. Native macOS is deferred.

Next: verified shared-packet execution path and authored partial-date support,
then development-only dry-run harness, real PDF review records and live quota/
case/repeat approval. Commit/freeze final protocol before held-out runs. Final
analysis/grounding/safeguards and report/PPT/demo remain separate subsequent work.
Do not auto-push this checkpoint; user review/approval is still required.

## Previous F-024 working agreement

PR #14 merge verified by fresh GitHub query/fetch. User authorized the next
integration/release chunk after merge. Local main fast-forwarded and F-024 branch
created; preserve all frozen status flags and private environment/runtime files.
User authorized committing/pushing this completed checkpoint after stress checks pass. Focus: repeatable
isolated offline real-server gate, clean startup, acceptance/failure evidence and
limitations. Dataset picker/design and Phase 5 remain separate.

## F-024 local checkpoint evidence

Automated/local integration checkpoint verified. `scripts/check_local_release.py`
starts a real CLI/Uvicorn server with a fresh ignored DB, pins fake-model/replayed
weather/no key/unusable loopback live endpoint and runs nine HTTP groups including
structured/PDF confirmation, restart/approval/resume, arithmetic flag, cancellation
and missing replay data. It keeps a finite report and code-only sample trace, then
stops only its own child. Tests prove inherited operator/live settings cannot
redirect storage/calls and forced gate failure cleans up its child.

Full offline suite: 1081 passed, two existing Windows skips and one existing
compatibility warning in 161.01 s. All 21 frozen hashes unchanged. No app/API/UI/
DB/dependency changes and no live/paid/frozen benchmark runs. Evidence guide:
docs/RELEASE_READINESS.md; work file F-024. Latest passing private artifact:
var/release-checks/check-k4vj7grk/report.json (nine groups) plus sample_trace.json.
Existing user preview on 8765 remains; gate-owned servers stopped. No files staged,
committed or pushed for this checkpoint. Final publication is authorized if the post-stress suite passes.

Next acceptance: independent teammate clean-checkout and native macOS; deferred
case-picker/UI polish; live gpt-5-nano and frozen Phase 5 comparisons/safeguard/
resource measurements; report/PPT/demo and final reproduction. Automated offline
PASS does not waive these pending requirements.

## Previous F-023 checkpoint agreement

User authorized starting review/resume UI. Fresh fetch confirmed progress PR #13
merged (efd1c2a, contains 173e211); local main was fast-forwarded and F-023 branch
created. F-023 is implemented/verified; user explicitly authorized commit/push
after final gap checks. PR merge remains a separate user action. Preserve existing frozen-file status flags: 21 hashes
match and content diff is empty. No dependency/API/schema/DB migration changes.

Review/override/request-more use explicit current version/run inspect/confirmation;
saved approval stays separate from explicit resume. Reload only reads lineage;
unknown responses retry identical action/body/timestamp. Original cumulative
budgets and unknown reservations persist. Expired/failed work recovers to review
without model/source I/O. Historical runs remain read-only, unsaved drafts are
protected and stale/concurrent reviews reject. See docs/REVIEW_UI.md and F-023.

Verification: full offline suite 1079 passed, two existing Windows symlink skips
and one existing Starlette/httpx warning (175.42 s). 15 review, 21 progress and 37
intake Node checks run in the suite. Real browser normal/lost-ack/reload/competing
reviewer/failure recovery/historical child flows verified. One accept receipt and
one approved child job; only two original parent/child model dispatches (inherited
audit rows are copies). Failed model call remains INTERRUPTED_UNKNOWN after
recovery and blocks new automated continuation. Wheel includes all eight assets.
No live/paid or frozen benchmark workflows. Native macOS remains pending.

Local offline preview: http://127.0.0.1:8765/ refreshed with new routes. Temporary
8769 QA fixture stopped after checks; private DB/screenshots stay ignored in var/.
User can save a synthetic example and explicitly investigate to reach review.
Live mode still uses each teammate's ignored .env and course gpt-5-nano only.

Remaining: Phase 4 integration/release gate next; deferred teammate case picker/UI
polish; Phase 5 three-mode protocol/accuracy/grounding/latency/resources; Phase 5
PII/injection/recovery evaluation; report/slides/demo/reproducibility handoff.
Prior checkpoints: F-020 API PR #11; F-021 intake PR #12; F-022 progress PR #13.

## Deferred team work

User will take teammates' help connecting existing datasets to the UI; keep this
out of the next progress/evidence chunk. Current template/saved DB are separate
from data/cases JSON. Dev has 12 cases; core 30 and attack 15 remain frozen for
evaluation only; real_dev_cases is a labeler's development copy. UI design polish
is also deferred. Handoff requirements: docs/TEAM_FOLLOWUPS.md.

## Completed checkpoints

- Phase 1 foundation and Phase 2 engine are merged (PR #4). Detailed historical
  reasoning is in DECISIONS D-001–D-049 and work files F-001–F-013.
- Basic PII handling, evaluated synthetic scanner, Windows-only tzdata and native
  private upload ACLs are merged in PR #5, checkpoint `00de997`, merge `d363258`.
  Read docs/PII.md, F-014, B-002, D-050–D-052 and eval/pii/README.md.
- PII development/holdout use the same templates; all 94 examples combined have
  69/79 detections, ten misses and one false positive. Unknown bare names,
  obfuscations and unusual addresses remain limits. Synthetic-only use remains.
- The environment runs without Codex-specific timezone paths. On Windows/OneDrive,
  use `uv sync --locked --link-mode copy`; macOS uses `uv sync --locked`.
  Native macOS verification is still pending before Monisha integration.

## Merged F-015 injection checkpoint (PR #6)

Implemented: bounded instruction screening, PDF full extracted-page audit preserved
through confirmation, prepared-source checks before post-preparation tools, weather
screening before dynamic follow-ups, scoped recommendation screening, and verifier
assertion/context screening before token reservation. Affected calls stop with
SECURITY_REVIEW_REQUIRED, sanitized security_signals and the normal saved human
review gate. Independent M1/M2 inconsistencies retain their normal outcomes.

Explicit finite mode tool allowlists supplement trusted arguments/fixed endpoints;
strict reply contracts and review state transitions remain authoritative with the
detector disabled. Evidence JSON framing escapes literal tag delimiters. Correction
errors retain allowlisted contract paths/types and replace unknown field names;
no rejected values are echoed. Legacy PDF drafts need re-extraction/redraft.

Verification: final offline Windows suite **791 passed, two privilege skips in
50.10s** after user-requested stress review; injection and boundary stress tests
include the earlier 70-test injection file plus 37 new stress probes. Full ordinary/white-text PDFs,
poisoned follow-up policy, forged review/tool fields, detector-disabled all-mode
permissions, scanner failure, safe correction errors and persisted review/export
paths passed. Two existing file-symlink privilege skips remain; actual junction and
ACL checks run. All 21 frozen evidence files match original hashes; data/ diff is
empty. No dependencies, real credentials, live endpoints or frozen workflows used.

Detector development measurement: 34 separate synthetic examples, 22 TP, three FN,
one FP, eight TN (precision 95.7%, recall 88%). All 22 supported patterns detected;
paraphrase/base64/Spanish challenges missed; quoted security-training text flagged.
This was not blind evaluation or course-model attack-success measurement. See
`docs/INJECTION_DEFENSES.md`, `eval/injection/README.md`, and decisions D-053/D-054.
The stress review found/fixed malformed model/weather crashes, raw weather error
echo, redirect-following clients and split-field/page gaps. Transport responses now
have byte/text bounds and sanitized metadata; weather validates aligned finite
measurements and corrupt caches. A separate 300 correlated mutation sweep detected
154/220 attacks, missed all 66 encoded forms, and kept 80/80 benign controls clear.
Encoded/paraphrased/non-English model influence remains unmeasured; this is not
independent or live attack-success evidence.

Prompt framing versions: baseline-v9-framed-evidence / policy-support-v7-framed-evidence.
System instructions/settings remain the same, but **live dev quality must be
remeasured before claiming the previous live results still apply**. No live calls
were made for F-015. Final frozen benchmark/security comparisons belong to Phase 5.

## Merged F-016 recovery checkpoint (PR #7)

Implemented at the merged checkpoint: additive SQLite v1 migration; validated durable limits/counters,
pending calls/reservations and private reply checkpoints; owner/heartbeat/expiry and
monotonic fences; atomic initialization, tool completion and review closure; explicit
idempotent recovery with conservative uncertain-time/usage accounting. Managed
writers reject missing/stale contexts. New local execution-state/recover commands.
See docs/RECOVERY.md for the exact behavior and limitations.

Final offline run: **854 passed, two existing Windows privilege skips, no warnings
in 63.22s**, including **59 recovery tests**. The second stress pass found/fixed
three active-time gaps at request binding, failure cleanup and cancellation. Earlier
831-test results and a test-only float-clock warning are superseded. A random-token PII assertion
was corrected to check the placeholder shape instead of assuming its HMAC contains
no digits equal to the original coordinate. The expanded repeated races/corruption and every managed writer
fence check passed. All 21 frozen evidence files match their original hashes;
pyproject.toml/uv.lock and frozen data have no diff. This checkpoint is now merged in PR #7.

Windows application control subsequently blocked the unsigned original .venv Python
launcher. No security settings were changed. Installed signed CPython 3.13.7 and its
signed standard venv work. Ignored var/recovery-test-py313 contains exactly the 21
existing locked packages, installed with uv.lock hashes; pyproject.toml and uv.lock
are unchanged. For this workstation's remaining test commands, use that interpreter
with PYTHONPATH set to the repository's absolute src directory. The original 3.12
environment was preserved. All 21 installed versions were checked against uv.lock
after the final run; artifacts and the runner stay ignored under var/. This is a local runner workaround, not a new dependency.

## Current F-017 review/resume work (second stress pass)

Saved human approval now queues a bounded child execution. Resume preserves parent
results/evidence, original limits and cumulative receipts, and accepts untrusted
supplemental context without amending authoritative data. Completed source checks
are retained; semantic context is reassessed. Review/resume replays are read-only,
stale/tampered requests conflict, cancellation fences late results, and crashed
children recover to review without external replay. Read docs/REVIEW_RESUME.md.
SQLite now migrates to v2; restore a pre-v2 backup when rolling application code back.

Second stress pass found/fixed ten failing saved-state probes: source input drift,
usage/result/receipt discrepancies, mode drift and malformed replay JSON. New
original-execution input hashes and receipt reconciliation block inconsistent
continuation. Legacy missing original input bindings require manual handling;
never backfill a digest as evidence of the past. Direct DB faults are not ordinary
request exploits. Final second stress regression: **927 passed, two existing Windows privilege
skips, no warnings in 76.48s**, including 27 new stress scenarios. See F-017.

Focused checks include actual subprocess exits, competing claims, queued/in-flight
cancellation, cumulative ancestry, unsafe prose, late PII, semantic fact binding and
CLI use. Earlier F-017 baseline: **899 passed, two Windows skips in 84.21s**; this is
superseded by the 927-test second stress pass above.
No dependencies, live model/weather calls or frozen workflows were used.

## Current F-018 sanitized tracing work

Second stress pass: eight saved-state fault probes failed and were fixed. Native
trace markers/signed initial limits prevent silent downgrade; append first/tail
authentication and lifecycle/pending-reservation reconciliation reject inconsistent
data. Twenty-one new stress scenarios include five review races and a head-write
failure after a model reply. Final second stress regression: **988 passed, two Windows file-symlink skips,
no warnings in 90.55s**. See F-018 and D-062.

Windows skips are exactly two real file-symlink fixtures denied with WinError 1314.
Junction/traversal/exclusive/ACL tests run. Do not change OS settings or mock them
as passing. A Mac teammate or permitted Windows session can execute the two named
tests in TRACING.md; native macOS validation remains pending.

Strict TraceEvent/SharedTraceExport contracts and SQLite v3 trace/head tables now
record code-only events atomically with lifecycle/call/check/decision/support and
review changes. IDs use opaque keyed refs; no raw prose/prompts/replies/credentials
or coordinates enter payloads. export-trace validates bounded scope/order/integrity,
head and accounting under a consistent read snapshot. Unknown cost/usage/latency,
inherited history and partial legacy coverage remain explicit. Read TRACING.md.

Thirty-seven trace scenarios and two contract fixtures cover modes/verifier,
continuations, replay, real process exits, cancellation, concurrency, atomic faults,
privacy/metadata canaries, corrupt encodings/head/summary and migration. First full
offline checkpoint: **966 passed, two Windows skips in 100.69s**; superseded
by the 988-test second stress pass above. All 21 frozen hashes match; dependencies/lockfile are unchanged.
No live endpoints, staging, commits or pushes. F-018 work file records details.

## Current F-019 controlled live validation and requested fixes

Own local course key verified without disclosure. Initial probe and one actual
fixed-control synthetic review/resume/replay/trace cycle passed. A live weather-label
false positive drove detector v2; user then requested fixes for its hyphen gap and
model-output formatting. Current source is detector v3, recommendation prompt v10
and strict semantic verifier v9. Versioned legacy reads remain supported.

Fixed common hyphenated URL commands without a source/vendor bypass. Exact quoted
current-source binding may recover explicitly cited misspelled IDs; unexplained,
foreign, ambiguous and nonexact references remain rejected. New strict judgments
require substantive missing facts or []; placeholder output gets at most one
correction on the same known remaining budget. Real conditions stay UNKNOWN.
Both calls/usage are audited, and raw rejected replies are not echoed.

Final offline run: **1034 passed, two Windows file-symlink skips, no warnings in
90.35s**. Additional live fixed-control check: four actual gpt-5-nano calls,
16910 tokens, two citation repairs, coverage satisfied, original limits/canary
checks/native trace preserved. Unsupported exclusion assertions and a bad source
reference still kept NEEDS_INFORMATION. No format retry was triggered in this
live sample; fallback correctness is offline evidence. See LIVE_VALIDATION.md.

Original live cycle remains immutable. Probe + original cycle + recheck total
46111 reported tokens/eleven calls, billing unknown. All 21 frozen hashes match;
no dependency changes or frozen claim tuning. No further paid calls needed now.
The same 34/300 detector development classifications are unchanged; v3 current
reports retain known misses and old v1/v2 historical reports. Raw runtime artifacts
and local credentials remain ignored. F-019 commit/push is now explicitly authorized; the user opens/merges the PR.

## Remaining work

1. Publish the explicitly authorized F-019 feature checkpoint; PR merge remains manual.
2. Monisha UI/demo integration and three-mode/frozen evaluation stay separate.
3. Retain native Mac/Windows file-symlink and model-quality limitations in handoff.

F-018 is merged in PR #9; SQLite remains v3. New protocol metadata needs current
code; restore the matching DB backup for rollback to an older binary. No live
quality/security guarantee follows from these finite checks.

## Important engine limits and calibration context

Only course gpt-5-nano is authorized. Settings: MAX_TOKENS 36,000; output caps 8,000;
reasoning_effort=low. Read D-038–D-048 and F-013 before changing policy logic or
settings. Historical Phase 2 live pass: 7/12 label matches, no false exclusion flags,
no READY_FOR_REVIEW results and a DEV-011 M3 miss. Those are measured limits, not
quality guarantees, and predate F-015 framing.

The code controls M1 arithmetic, M2 declared policy dates, required-check completion
and M3 with narrative excluded-cause terms plus supported checker findings. The
checker is fallible. Baseline keeps one recommendation/no checker and cannot reach
READY under required-check rules. Fixed/dynamic use the shared checker budget.
Only output allowances are reserved; total input+output token ceilings are not
proven. Unknown usage stops later calls. Weather gets one transient retry;
cancellation rejects late worker writes. Explicit escalation stop is deliberately
omitted (D-048). Durable budgets/leases are merged; F-017 adds explicit human-authorized continuation locally.

## Data, source and operational constraints

- Never execute core_cases.json or attack_cases.json outside the evaluation harness;
  use only dev/synthetic security examples for tuning. Never edit frozen evidence.
- Open-Meteo educational-use terms/provenance were validated; weather is regional
  reanalysis context, not proof of property damage. Weather attack timeout simulation
  remains for the frozen evaluation harness.
- Policy PDF is instructor-approved private educational material. Preserve bound
  policy/version/hash and quote locations; don't substitute another source.
- `--fake-model` does not disable live weather; select REPLAYED explicitly. CLI
  investigate persists intake/run/review and rejects duplicate IDs. case-state is
  private; use explicit export-evidence for masked shared output.
- Raw uploads/drafts/canonical packets/results/DB backups remain private in ignored
  var/. Complete sanitized tracing and automated retention are not implemented.
  Manual after-demo cleanup must follow course retention requirements.
- Course quotas/pricing remain unknown; HTTP 429 is RATE_LIMITED. Do not claim cost,
  speed, security or detection reliability without relevant measurements.
- Dependency vulnerability audit remains unverified (pip_audit not installed).
- Git still shows historical frozen-file M flags although raw hashes and actual
  data/ diffs are unchanged (B-002). Do not reset/stage those flags as content edits.
- The global pre-push hook invokes plain pytest: activate the permitted project test
  environment before an approved push. Do not bypass it or expose environment contents.

## Session checks

Read AGENTS.md, CONSTRAINTS.md, current work file and relevant architecture/flow.
Fetch/check branches before edits, run appropriate offline checks, record meaningful
decisions, and update this file before handoff. F-017 is merged; F-018 is local only, with no commit/push authorization.


Checkpoint note: this authorization covers F-017 source, tests and related planning/
Markdown/handoff documents. User opens/merges PR; no PR creation or merge authorized.
All 927 tests were offline with fake model replies; no live gpt-5-nano call was made.
Live synthetic validation through the course-managed gpt-5-nano endpoint remains
pending before Phase 3 sign-off. Real credentials stay only in local .env, never Git.


F-018 publication authorization: the user explicitly requested commit and push
after the 988-pass/two-Windows-skip stress result. Include related planning, docs
and tests; exclude .env/private runtime data. Live course-managed gpt-5-nano
validation remains pending. Prior local-only/no-push notes describe earlier states.


Publication note: user explicitly authorized this F-019 commit/push after the
1034-pass/two-skip offline result and bounded live nano recheck. Include code,
regressions, versioned synthetic detector evidence and relevant docs. Exclude real
.env, credentials and private var/ runtime artifacts. Prior no-push notes describe
historical authorization. Source/model uncertainty remains; no full quality or
security sign-off is implied. No extra live calls are necessary for publication.

## Historical F-022 stress pass and planned remaining work

User authorized commit after the last stress check (2026-11-16). 50-click start,
retry and cancellation bursts preserve one job and original mutation bodies;
30 obsolete case reads, half failing, delivered in reverse order cannot replace
the final case. All 21 progress checks pass; affected Python API/UI regressions
39 passed with the existing compatibility warning. The previous full 1078-test
suite remains valid: production code is unchanged since that run. No live calls.
User preview restarted on port 8765 with new routes; temporary QA servers stopped.

Six practical remaining chunks (not six new formal phases):
1. F-023 review/override/request-more/explicit resume/recovery UI (Phase 4D).
2. End-to-end integration, failures, clean startup and release gate (Phase 4E–J).
3. Deferred teammate development-case import/picker and UI polish; preserve gates.
4. Phase 5 protocol/build freeze, three-mode triage/grounding and latency/resources.
5. Phase 5 attack/PII/recovery evaluation and reproducible analysis/failure records.
6. Phase 5 final report, slides, demo rehearsal and teammate reproducibility handoff.
Core/attack runs only through the frozen evaluation harness. Native macOS and
live gpt-5-nano checks remain explicit integration/evaluation requirements.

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

Checkpoint publication authorized by user: commit/push the completed F-023 branch, including planning/handoff docs, excluding environment files and private runtime data. No PR merge authorized.

## F-024 final stress review

Three concurrent isolated real-server gates each passed all nine groups. Added
proxy-free/no-redirect probes and unique post-bind readiness receipts from an
owned QA CLI child; collided ports cannot borrow another server's healthy response.
Four focused tests verify inherited live/proxy/storage isolation, failure cleanup,
port collision preserving the other server, and redirect rejection. No production
app/CLI/API/schema/dependency changes. User authorized commit/push after the final
regression passes; PR merge remains separate. Keep platform/live limits explicit.

## Final publication check (2026-11-16)

Post-hardening full offline suite: **1083 passed, 2 existing Windows skips, 1 existing
Starlette/httpx warning in 159.26 seconds**. All four targeted gate tests and all
three concurrent nine-group gates passed. No owned gate child processes remain;
21 frozen hashes match. User authorized commit/push after these checks; PR merge
still requires separate authorization. Include QA/planning docs, exclude .env and
private runtime artifacts. Native macOS/independent teammate/live evaluation remain
explicitly pending; no product code/dependency change or paid workflow run.

## F-025 extra stress review

User requested another stress review and a remaining-work outline. Added the
scoring rubric document to pinned hashes (a rubric change must invalidate a draft).
17 focused tests pass, including consistently rehashed answer leakage, normative
rubric drift and oversized-artifact rejection. Four simultaneous CLI prepare +
verify pairs produced distinct private directories with identical protocol hashes,
zero model/tool/workflow execution: protocol-47hlldg3, protocol-ko4oid59,
protocol-u9n2kr45 and protocol-p5osc8yw. No commit/push authorization for F-025.
The post-fix full regression result follows when completed.

Five practical remaining chunks after this draft setup:
1. Shared-packet execution harness and partial-date declaration support, then safe
   development-only dry runs. Preserve facts and isolate mutable case/run state.
2. Approved/frozen three-mode core comparison, independent grounding grading,
   accuracy/confusion and active latency/token/resource analysis. Requires actual
   PDF confirmations and live case-count/repeat quota approval before dispatch.
3. Safeguards evaluation: 15 linked attacks, PII classes/outbound masking, and
   recovery/cancellation/budget faults; report detection versus behavior separately.
4. Deferred team UI development-case picker/import and design polish, preserving
   current safety/version/confirmation controls.
5. Final report/PPT/demo, reproducibility package and independent teammate checks;
   native macOS remains explicitly deferred until later.

## Final F-025 post-stress verification

Full offline suite: **1100 passed, 2 existing Windows skips, 1 existing warning in
113.53 seconds**. All 17 focused protocol tests and four parallel prepare/verify
pairs passed. Stress bundle var/evaluation/protocol-47hlldg3 verifies with hash
fa29ce0fc79b379ac993b9af3ec8d40000701d1427b1a2c249f62d37d9d1f6b9.
All 21 frozen hashes remain unchanged; no application/dependency changes, no
model/tool/frozen workflow execution and no files staged/committed/pushed.
Scoring-document pinning invalidates old pre-fix bundles by design. Current draft
is ready for user review before commit; execution prerequisites remain pending.

## F-025 publication authorization

User approved committing this verified checkpoint after stress review (1100 full
suite passes, 17 focused protocol checks, four deterministic parallel bundles).
Push completed feature under the standing agreement; do not merge its PR without
separate authorization. Private bundles/.env/runtime/frozen data stay excluded.
Commit changes build_revision, so old draft bundles intentionally become stale;
prepare a fresh private draft against the new commit before further planning.
No frozen evaluation execution or live quota is authorized by this commit.


### Guided UI revision — 2026-11-28 (local, no commit/push)

The first cleanup still required insurance knowledge. The revision starts with
one filled-in DEV-009 example, separates story and bill into two screens, opens
the check screen after saving without dispatch, and explains saved outcomes in
plain language. Modes, source records, check revisions and budgets remain
expandable. All original controls, IDs and submission values remain available.
The result displays server-calculated discrepancy amounts without JavaScript
money calculations. PDF attestation, review confirmation, approval/resume and
all backend rules remain unchanged. Opening saved claims never starts work.
Affected UI suite: 12 passed (existing Starlette warning). Full regression and
release verification are recorded below after completion. No paid model calls.

Guided revision final verification: full stable offline regression **1308 passed,
2 existing Windows skips, 1 existing Starlette warning**, 360.29 seconds
(var/ui-guided-full.log). Local release gate **PASS / 9 groups**:
var/release-checks/check-pd1n_kiv/report.json. HTML parser confirmed all 151
original IDs retained (170 current), no duplicate IDs or unbalanced tags.
Browser verified DEV-009 story -> bill -> save -> explicit offline check,
persisted result after reload, source amounts 600/555/45 visible without opening
technical details; saved claim details remain accessible. Invalid claim fields
reveal closed sections; invalid bill total keeps the invoice screen and input.
DEV-012 PDF draft stays unconfirmed with investigation disabled. Restart warns
on dirty edits. Desktop 1280 and narrow 430 had no horizontal overflow; viewport
reset. Preview left on welcome screen. No paid calls, commits or pushes.


### Review choices and recommendation navigation — 2026-11-30

Added a read-only Back to recommendation button next to human review. It scrolls
and focuses the selected run's result without changing the URL hash, sending a
request or losing the review draft. Clarified that overriding to NEEDS_INFORMATION
records a final human category and completes review, whereas REQUEST_MORE_EVIDENCE
saves follow-up approval and requires a separate resume. No enum, contract,
workflow, budget, model prompt or server behavior changed. Browser verified
navigation preserves override category/reason and case/run hash; both branches
show distinct explanatory text. Test-only in-memory drafts were discarded;
no human decision was submitted and no model calls were made for verification.
User still prohibits commits and pushes. Branch includes current origin/main
(fetch comparison 0 ahead / 0 behind); existing local changes preserved.


### F-037 explicit invoice follow-up — 2026-11-30 (local only)

An observed DEV-009 automatic follow-up selected POLICY_EXCLUSIONS for a bill
question. Its child hit BUDGET_TOKENS_EXHAUSTED after policy proof reset, leaving
coverage and exclusions unresolved. This saved historical run is not changed.

The UI now requires an explicit subject. Invoice amounts sends the existing
singleton followup_checks=[ARITHMETIC], accepted only for a sealed MISMATCH.
This is a deterministic explanation of saved Decimal amounts: no model or source
calls, no new context/facts, no invoice amendment and no outcome upgrade. Existing
parent policy findings, statuses and audits carry into the child with original
assessment timestamps and usage, explicitly labelled inherited. The check registry
still validates the carried proofs; no proof gate is bypassed. Mixed arithmetic
and source plans are rejected. New facts require a separately approved context
reassessment, which retains the existing conservative policy-reset behavior.

Legacy AUTO receipts retain their old behavior. No schema fields or enum values
changed. Approval/resume, immutable parents, security screening, idempotency and
original cumulative limits remain. Partial budget results now retain code-proven
M1 findings; old partial records get accurate mismatch/budget-stop UI explanations.
Policy semantic reliability and gateway/model budget limits remain limitations.
No budget increase, new dependency, prompt tuning or benchmark rerun.

Verification so far: 78 focused tests passed. Isolated offline browser test on a
SQLite backup of DEV-009-feeb138a completed approval/resume/reload: all six statuses
retained as inherited, calculation 600/555/45, reported calls 4 and tokens 22466
unchanged; no paid calls. Original live database not modified by this test.
Full regression and release gate are recorded in F-037 after completion.


Final verification: full stable offline suite **1317 passed, 2 existing Windows
skips, 1 existing Starlette warning**, 310.37 seconds (var/f037-full.log).
Release gate **PASS, 9 groups**, var/release-checks/check-2yta92wj/report.json.
Browser verified an isolated backup of the real synthetic six-check parent:
approval states invoice-only, resume makes no model/source calls, all six statuses
and original semantic audit timestamps survive inheritance, output gives
600/555/45 and asks for external explanation, reload retains the result. Original
live run was read only; its token-exhausted partial result now has accurate UI
copy. Idle live server restarted on port 8001 with saved database preserved;
no paid calls. Work remains local, uncommitted and unpushed. Baseline file's
legacy CRLF line endings retained after the full run; no semantic edit followed.

### F-038 demo presentation polish · 2026-11-30

Preview copy based on local main at `6d53b96`. Navy and cobalt palette, shorter
labels and guidance, a prominent recommendation, and expandable findings and
diagnostics. The demo walkthrough uses the revised labels. See
[F-038](work/F-038-demo-presentation.md) for verification and scope.

F-038 follow-up: review validation now displays beside the button and moves focus
to the message. The confirmation dialog identifies the action before saving.

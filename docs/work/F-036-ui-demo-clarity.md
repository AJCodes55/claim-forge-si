# F-036: Clearer UI and development-case walkthrough

Status: VERIFIED CHECKPOINT, publication authorized 2026-11-30. Owner: Abhee with Codex. Started: 2026-11-28.
Branch: feature/ui-demo-clarity. Rollback point: 70ebec3.
Current instruction: publish this checkpoint; no PR merge authorized. Earlier no-push notes are historical.

## Scope

Presentation files only under src/adjudicator/ui/, plus documentation. Preserve
all backend/API/model/check/budget/approval behavior and frozen evaluation data.
Make intake, explicit investigation and human review easier to follow. Document
DEV-009 and the case matrix with limitations from prior-course feedback.

## Changes

- Next-step guidance and lifecycle stage indicator, with explicit post-intake
  navigation that never starts work.
- Workspace/case picker first in document order; readable responsive layout.
- Saved recommendation before checks and technical accounting. Source references,
  arithmetic/weather details, run metadata and usage remain accessible in native
  disclosures. Cancellation and review gates remain explicit.
- Added navigation to human review without replacing the case/run URL hash.
- Added a discrepancy explanation so SATISFIED execution isn't confused with a
  consistent invoice. No calculation/outcome changes.
- TEST_CASE_WALKTHROUGH.md distinguishes development labels, measured predictions,
  scenario completeness and remaining scientific/reproducibility limits.

## Verification

- Existing intake/progress/review/dev-picker tests: 12 passed, one existing warning.
- Browser: loaded DEV-009, saved it, explicitly ran fixed sequence offline;
  M1 flagged L2 (600 stated, 555 calculated, 45 difference). Inspected saved
  sources, previewed/backed out of review, confirmed acceptance, reloaded and
  retained completed review. Fake model + replayed weather; no paid calls.
- Responsive DOM checks: desktop 1280 viewport, scroll width 1265 (no overflow),
  columns 260/932.667 px. Narrow 430 viewport, scroll width 415, one-column checks.
  Temporary viewport override reset. Visual inspection performed on both layouts.
- Full stable offline run: 1308 passed, two existing Windows file-symlink skips,
  one existing FastAPI/Starlette deprecation warning, 373.10 seconds. Log:
  ignored var/ui-demo-clarity-full-stable.log. The first run caught source drift
  in two harness checks because UI edits occurred during execution (1306 passed,
  one failed, one setup error); rerunning with stable source passed all tests.
- Real-server release check: PASS, nine groups, report
  var/release-checks/check-9yhgv09_/report.json. Affected UI suite rerun: 12 passed.
- Browser: DEV-005 missing tax stayed NEEDS_INFORMATION; saved context-only
  approval, reloaded it, explicitly resumed and returned to review. Context did
  not silently amend invoice values. Queued-approval guidance distinguishes saved
  approval from active execution. DEV-012 PDF uploaded/extracted; investigation
  stayed disabled before human confirmation. No fake attestation was submitted.
- Final wording cleanup points to the new location of usage details and removes
  conflicting section numbers. After that copy edit: affected UI suite 12 passed,
  nine-group release gate PASS (var/release-checks/check-dt5ephhy/report.json),
  git diff --check clean apart from Git's informational checkout-line-ending notice.

## Pickup notes

Existing local core/attack/PDF/weather status differences predate the task.
Do not discard or stage them. No backend, dependency or study change. Original
results stay attributed to their frozen builds, UI demo uses this later worktree.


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

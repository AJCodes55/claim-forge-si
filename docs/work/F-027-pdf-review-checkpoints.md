# F-027: source-bound human PDF review checkpoints

Status: VERIFIED LOCAL TOOLING; actual human reviews pending. Base/rollback: 0f11847 (merged PR #17).
Branch: feature/phase5-pdf-review-checkpoints. User approved commit/push after stress verification (2026-11-17).
Plan/SRS: Phase 5A/5B prerequisites, FR14 and SEC05.

Prepare an isolated private intake workspace from verified label-free PDF input
rows, real bounded upload/extraction, explicit unconfirmed draft templates and
source hashes. Accept only explicit reviewer-attested typed confirmation requests,
atomically save application confirmation plus evaluation audit receipt, and export
verified status/records. Preserve source/draft/case identity, edited-value notes,
restart/idempotence and failures. No model client, workflow, grader reference invoice,
UI start endpoint, live execution or frozen dataset changes. Human review is not
created by the agent. Existing product schema/dependencies remain unchanged.

Test development PDFs only; source drift, stale/wrong case/draft, duplicate and
conflicting actions, unreviewed templates, path bounds and transaction failure must
fail closed. Prepare/report are not evaluation or coverage decisions. Existing
frozen/workflow and quota gates stay closed; macOS remains deferred.


## Implemented and focused verification

Source-checkout pdf_review.py supports prepare/status/explicit confirm. It hashes
real source copies, exports only extraction-derived unconfirmed templates, and
atomically commits product confirmation plus its evaluation audit receipt. Status
reconstructs the reviewed request, validates action/audit hashes and authoritative
invoice/state, and preserves failures. No product code, API, schema or dependencies
changed; protocol code hashes now include the helper.

52 focused tests passed in 55.86 s (26 new review tests and existing protocol/runner
checks). Coverage includes strict attestation, case/artifact/draft/version/source
binding, notes for edits, duplicate/conflicting actions, atomic rollback after a
receipt-insert failure, source/draft/claim/invoice and receipt drift, bounded paths,
input replacement after verification and extraction failure accounting. Tests use
only synthetic development submissions, never human reviews or holdout workflows.

Actual review workspace: var/evaluation/pdf-review-f9_s9fmo, pinned draft bundle
var/evaluation/protocol-3cqxx88d. CLI status verified: 0 confirmed, 2 pending,
0 failed, model_calls 0, workflows_executed 0. DEV-002 and DEV-012 each extract one
page with no field gaps/warnings; pypdf emits xref recovery logs on the underlying
fixtures. Source bytes were not repaired or rewritten. All 21 frozen hashes match.
Human reviewers must compare actual PDF values and explicitly submit review.json;
agent-created regression confirmations are not substitutes. Runner consumption is
still a separate integration step; live quota and final freeze remain pending.

Full offline regression: 1151 passed, two existing Windows skips, one existing
Starlette/httpx warning in 228.83 s. No application changes followed that run.
No files staged, committed or pushed.


## 2026-11-17 final stress review

Fresh fetch: origin/main still 0f11847 and included in this branch. Fixed missing
claim-artifact/metadata and pending-version checks, transactional status snapshots,
and safe atomic report replacement. Eight additional tests cover these identity
changes, identical/competing concurrent reviews, fresh-process verification, report
link rejection and replacement failure preservation/temporary cleanup. All 34 PDF
review tests passed in 54.15 s. No model/frozen workflow calls or human reviews.
Previous unconfirmed workspace is now stale because helper code changed; regenerate
against the final merged build, never silently rebind it. Final regression after fixes: 1159 passed, two existing Windows skips, one
existing Starlette/httpx warning in 281.45 s. No source changes after that run.
All 21 frozen hashes unchanged. User approved commit/push after stress checks.

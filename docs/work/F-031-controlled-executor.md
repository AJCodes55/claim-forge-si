# F-031: controlled course-model execution and saved-results export

Status: VERIFIED LOCAL CHECKPOINT. Base/rollback: d7d97bc (merged PR #20).
Branch: feature/phase5-controlled-executor. User approved commit/push after verification.

Finish the execution/export gap rather than expand product scope. Freeze verified
label-free authoritative inputs/review receipts and a v1 task manifest against
committed code/protocol. Require explicit scoped approval hash and session call/
reserved-output ceilings; persist reservations before I/O and stop on unknown usage.
Consume a plan at most once and never replay after crash. Keep original inputs and
paired initial packets isolated, honor trusted replay fixture/fault settings, and
export complete terminal records/canonical private results/masked evidence/traces
for offline analysis. Recovery here is export-only, not model replay.

Tests use synthetic development cases and mocked course-client HTTP only. Do not
execute held-out workflows, actual live requests or fabricate human confirmations.
No new dependency/app DB migration; final source reviews, course quota and operator
approval must precede real calls. Source constraints/frozen hashes stay unchanged.


## Focused verification

Initial end-to-end checks passed (seven, then nine). A replay test incorrectly
assumed a development TIMEOUT case; it failed before dispatch. Authored timeout
cases are held out, so the corrected test injects the same finite control into
DEV-001 in memory without touching data files. All controller/session/replay checks
then passed (35); the broader existing comparison/review gate passed 113 checks
(189.03 s). Final protocol-v3/source-equality gate passed 53 checks (54.30 s).

Coverage includes real course-adapter code with mocked HTTP, unknown usage/global
ceilings, concurrent reservations, one-shot claims, late-reply fencing, interruption
export without replay, source and rehashed-plan tamper rejection, PDF receipt
lineage, partial checkpoint preservation, failed preparation isolation, replay
context/fault isolation, gateway/build/cohort gates and immutable export checks.
No actual human approvals, live requests or held-out workflow executions occurred.
App SQLite/schema and dependencies stay unchanged. Full regression is pending.


## Readiness and build evidence

Real CLI inspect against var/evaluation/protocol-tkppng7t reported zero model calls/
workflows. Primary evaluation: 45 sources, 135 tasks, eight missing human PDF
confirmations (CORE-02/03/06/19/22/25, ATK-04/13). Development: 12 sources, 36 tasks,
two missing confirmations (DEV-002/012). committed_build=false is expected while
this feature is uncommitted. No Settings/key read occurs in inspect/freeze.

Offline wheel build with UV_LINK_MODE=copy passed; evaluation/session.py packaged,
no environment/runtime artifacts. All 21 frozen hashes match. Actual human reviews,
course quota and final build/input approval remain explicit real-run prerequisites.

Final offline regression: 1256 passed, two existing Windows skips, one existing
Starlette/httpx warning in 336.76 s. No source changes after this run. Offline wheel
and readiness CLI passed; all frozen hashes unchanged. No files staged, committed
or pushed. No actual live requests, held-out workflows or human confirmations.

Publication approved 2026-11-17 after the verified checkpoint. No actual course
requests or held-out workflows are authorized by publishing this code.

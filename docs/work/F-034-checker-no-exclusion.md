# F-034: continuous exclusion quotes and clause-specific checking

Status: Done · Owner: AJ · Started: 2026-11-21
Branch: `feature/followup-checker-no-exclusion`
Rollback point: `b09693e` (merged F-033 tree, PR #28)

## Scope

Option (c) combines a continuous quote per exclusion with a clearer semantic
checker instruction. The checker assesses whether the claim states the cause
excluded by the cited clause. Required checks, readiness, and M1–M3 stay as they
are. The frozen held-out run remains the primary result.

## Steps

1. [x] Add regression tests and verify they catch the guide and prompt defects.
2. [x] Fix the guide and checker, record D-081, and run the tests and release gate.
3. [x] Commit the build, prepare the protocol, and package fresh PDF reviews.
4. [x] Show AJ the returned invoice changes before confirming each review.
5. [x] Freeze 36 development tasks and obtain AJ's approval of the exact plan hash.
6. [x] Execute once and compare with the two F-033 runs in `docs/FOLLOWUP_RESULTS.md`.

## Verification

- Before the fix, four focused tests failed on multiple quote candidates, the
  missing checker instruction, and the old verifier trace version.
- After the fix, 107 guide, rule, verifier and trace tests passed. They show that
  the workmanship quote binds, a supported NO_EXCLUSION can satisfy the check,
  unsupported no-neglect cannot reach READY, and stated neglect still flags via
  M3. The checker replies in these tests are scripted.
- Full offline suite: 1,300 passed, two skipped, one existing Starlette warning.
  Local release gate passed all nine checks. `pip-audit` reported no known
  vulnerabilities in the local environment. `schemas.py` retained CRLF.

## Run setup

- Build `c730eda`. Fresh protocol `var/evaluation/protocol-j0e3nm7a` and review
  workspace `var/evaluation/pdf-review-ia232jug`. Abhee (DEV-002) and Monisha
  (DEV-012) signed and attested to the PDF reviews. AJ saw the changes before
  confirmation. Invoice fields and discrepancy notes matched both drafts.
- Execution `var/evaluation/execution-ctn9dz7n`. AJ approved plan SHA-256
  `12e4bfa655b77804973f5d27177332cddfb45b54c9b80e46e18111d831a72bf0` for 36 tasks,
  150 calls and 1,200,000 reserved output tokens. No commit from freeze through
  execution. The validated export has manifest SHA-256
  `a2d71ce091dccf5d336a6c594f99ef476da16221c74b0ccab5e364edd537bccd`.

## Results

All 36 tasks saved in the single execution. The comparison reproduced the two
F-033 runs and found one correct READY (dynamic DEV-003, zero replans). Fixed and
dynamic both matched the DEV-011 flag label with incorrect supporting reasons.
Workmanship quotes bound in 22 of 24 fixed/dynamic tasks, compared with zero in
F-033 after. See `docs/FOLLOWUP_RESULTS.md` for the category and checker audit,
usage and limitations.

# F-034: continuous exclusion quotes and clause-specific checking

Status: In progress · Owner: AJ · Started: 2026-11-21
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
3. [ ] Commit the build, prepare the protocol, and package fresh PDF reviews.
4. [ ] Show AJ the returned invoice changes before confirming each review.
5. [ ] Freeze 36 development tasks and obtain AJ's approval of the exact plan hash.
6. [ ] Execute once and compare with the two F-033 runs in `docs/FOLLOWUP_RESULTS.md`.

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

After this build is committed, generate a fresh protocol and review workspace.
Show AJ any changes from the returned DEV-002 and DEV-012 files before confirming
either review. Use the F-033 development limits of 150 calls and 1,200,000
reserved output tokens. Wait for approval of the exact plan hash before a single
execution, with no commits from freeze through execution.

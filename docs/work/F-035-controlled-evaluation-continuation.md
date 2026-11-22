# F-035: continue a stopped controlled evaluation

Status: Implemented. Live continuation requires a new plan approval.
Rollback point: `a78c78f`.
Branch: `feature/followup-checker-no-exclusion`.

Keep each finalized attempt and its original approval intact. Freeze a separate
continuation with the same cohort and only previously unstarted tasks eligible
for dispatch. Charge every earlier call and reservation, including uncertain
usage, against the original ceilings. Keep uncertain usage visible in the
combined export. One approved child may claim each stopped parent.

The requested parent is the second F-034 attempt. It saved tasks 1–48. Task 49 is
CORE-13 baseline. Before any new model call, verify the original artifacts and
present a new plan hash for approval.

The stopped parent reserved 161 calls and 1,287,693 output tokens. The remainder
is 439 calls and 3,512,307 output tokens for the 105 unstarted slots. Its unknown
call and saved fallback are retained in the history.

Offline tests cover immutable parent artifacts, wrong approval, tampering,
remaining budget enforcement, competing children, exact shared packets after a
mid-source stop, and chained continuations. The local release gate passed all
nine checks. No held-out workflow was executed during implementation.

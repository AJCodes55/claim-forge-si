# F-011: Phase 2H application-enforced investigation budgets

Status: DONE (local commit only) · Owner: Codex, closed by Kiro · Started: 2026-11-12 · Completed: 2026-11-12 · Rollback point: `c7829ba`
Plan reference: PLAN 2H; SRS FR08 and shared verifier allowance

## Working agreement
Keep `feature/phase2-completion` active; commit locally and do not push. Preserve IDE workspace. Never read/print/stage .env.

## Scope
One run budget for preparation, tools, evidence-dependent replan, recommendation and optional verifier. Reserve before dispatch, track immutable counter snapshots in case state, pass remaining active-time deadlines, validate reported token usage, and save honest budget-stop partial results at review. Output reservations are not a guaranteed total-token ceiling; unknown usage blocks further model calls. No new dependencies, live calls, retries, active cancellation, full 2I validation or Phase 3 crash recovery.

## Steps
1. [x] RED→GREEN core budget limits, clock and model wrapper.
2. [x] Integrate engine/recommender/verifier shared allowance and partial budget stops.
3. [x] Include preparation and persist still-owned case counter checkpoints; wire existing Settings limits.
4. [x] Verify exact boundaries, shrinking deadlines, unknown/over-budget usage, partial review and offline modes.
5. [x] Review, update docs and commit locally.

## Tried
- Separate counters per mode/verifier (pre-2H) double-charged shared calls; replaced by one `RunBudget` passed through every layer, with verifier audits storing only their own delta.
- Reserving only output tokens cannot bound input tokens; kept as a disclosed limitation in `validation_errors` instead of claiming a 12,000-token ceiling.
- Missing usage or a transport exception is settled as unknown and closes later model allowance (no silent retry).
- Counter checkpoints update the owned INVESTIGATING snapshot without a version bump, so review/version guards are unchanged.

## Verification
Baseline: fetch succeeded; branch contained origin/main (ahead 4, behind 0).
- `uv run pytest -q` → 592 passed (offline). New: `test_budget.py` (17), `test_budget_service.py` (4), `test_engine_budgets.py` (8), `test_verifier_budgets.py` (4), `test_client_deadlines.py` (2).
- Covered: exact tool/replan limits, zero-replan NO_FOLLOWUP, preparation counted on the same clock, impossible preparation limit fails before work, weather/targeted retrieval denied before dispatch with evidence kept, shrinking weather/model deadlines, late reply charged not returned, unknown/over-budget usage, zero-token allowance, shared verifier allowance without double counting, partial result at review after restart, checkpoint visible before external call without version bump.
- CLI smoke (`APP_PROFILE=test`, temp SQLite, `--fake-model --weather-mode REPLAYED`): baseline → tool_attempts 2, model_calls 1, CHECKS_COMPLETED; dynamic → tool_attempts 3, CHECKS_COMPLETED; both carry the budget-limitation notes.
- Not run: live model/weather calls; `pip_audit` still unavailable. No new dependencies.

## Pick-up notes
Next 2I full finding/check/outcome validation. Cancellation/retries remain 2J; durable reservations/leases/recovery Phase 3. Do not redispatch an immutable prior run.

# F-012: Phase 2I outcome validation and 2J stops/retries/cancellation

Status: DONE (local commit only); the blocked M2/M3 + policy criteria were finished in F-013 · Owner: Kiro · Started: 2026-11-12 · Rollback point: `8f8ecc2`
Plan reference: PLAN 2I, 2J, "Phase 2 Finding and outcome validation gate"; SRS FR09, FR12, FR17

## Working agreement
Keep `feature/phase2-completion` active; commit locally and do not push. Never read/print/stage .env.

## Scope
2I (unambiguous part):
- Outcome reads the required-check registry in trusted code: any check that is not SATISFIED, or not recorded, blocks READY_FOR_REVIEW even when the model and `unresolved_issues` say nothing.
- An M1 flag carries a trusted, rule-tagged finding with expected vs stated amounts.
- One bounded correction call for a schema-invalid model reply in FIXED/DYNAMIC modes, inside the shared budget. Baseline keeps exactly one recommendation call (FR16).
- Model-supplied verification/materiality fields stay rejected (contracts forbid extra fields).

2J:
- Weather TIMEOUT/ERROR gets at most one retry, only when the shared budget still has a tool attempt and time; a recovered attempt supersedes the failure in the registry.
- `cancel_case` service: a cancelled run cannot dispatch another call or record a late result.

Out of scope (needs a team decision, see Pick-up notes): M2/M3 enforcement and criteria that let POLICY_* checks become SATISFIED. CLI/HTTP cancel (Phase 4), crash recovery/leases (Phase 3). "Explicit escalation" stop skipped by decision D-048.

## Steps
1. [x] Registry-driven outcome + M1 finding in `verification/service.py`.
2. [x] Bounded correction in `workflows/baseline.run_recommendation` (nonbaseline only).
3. [x] Weather retry in `workflows/engine._weather`.
4. [x] `cancel_case` + late-result guard (`RunBudget.checkpoint`).
5. [x] Tests, docs, commit locally.

## Tried
- Registry gate added first: all 592 existing tests still passed, which showed no test pushed a READY result through validation. New tests now cover it.
- `test_engine.py` missing-weather test reused one attempt ID for the retry and hit `LedgerConflict`. The real adapter generates a fresh ID per call, so the fake now does too. Its tool count is now 4 (prep 2 + weather + retry).
- Mutation checks: removing the post-response `checkpoint()` fails the cancel-during-weather test; disabling the retry fails the recovery test.

## Verification
Baseline: 592 passed at `8f8ecc2`.
- `uv run pytest -q` → 609 passed offline. New: `test_outcome_validation.py` (8), `test_stops.py` (9).
- Covered: model READY + empty unresolved → NEEDS_INFORMATION; satisfied weather still blocked by POLICY_*; unrecorded checks are gaps; M1 rule finding; forged `is_material_inconsistency` rejected with no baseline retry; one correction in fixed (no echoed values); repeated invalid output stops after one correction; correction denied when usage unknown; timeout→OK recovery with superseded attempt; two failures stop after one retry; NO_DATA not retried; retry skipped without allowance; cancel during weather (no late evidence, no model call); cancel during model call (late reply discarded, no result); cancel idempotent/versioned/terminal; completed case cannot be cancelled; narrative instructions cannot add tools outside the allowlist.
- CLI smoke (`APP_PROFILE=test`, temp SQLite, `--fake-model --weather-mode REPLAYED`): ready fixture → NEEDS_INFORMATION in baseline and dynamic; mismatch fixture → FLAGGED with `rule-m1` first.
- Not run: live model or weather.

## Pick-up notes
Decision needed before the rest of 2I:
1. **Declarations input.** C3/C5 and M2 need the policy period and deductible amount. They live in the case manifest `declarations`, not in `ClaimInput`, so runtime code cannot see them. Options: add optional `declarations` to `ClaimInput` (schema bump and fixtures), or store a trusted declarations record at intake.
2. **POLICY_* satisfaction and M3.** These need SUPPORTED semantic assessments, but `investigate_case` passes no verifier client. Decide whether fixed/dynamic run the verifier (extra calls, counted), and how a finding maps to a check.
Until both are decided, READY is unreachable in every mode (D-036).

# F-007: Phase 2D citation location and semantic support

Status: DONE · Owner: Codex · Started: 2026-11-11 · Completed: 2026-11-12 · Rollback point: `c84e62f`
Plan reference: PLAN 2D and citation portions of the validation gate; SRS FR03, FR09, FR15, FR17

## Working agreement
User instruction 2026-11-11: keep `feature/phase2-completion` active until Phase 2 is finished. Commit completed work locally. **Do not push** unless the user changes that instruction. This supersedes the earlier routine-push authorization for this work.

## Scope
Verify citations against the actual fixed policy and current run's evidence, then assess support for the particular assertion with exceptions/context retained. Persist scoped immutable assessment records, method/version/rationale and model usage. Unsupported or unknown policy conclusions remain unresolved. Baseline retains its one recommendation call; absent a separate permitted semantic assessment, it cannot claim support. No full outcome rules, adaptive engine, PII scanner, execution recovery or final human citation grading in this work package.

## Steps
1. [x] Add compatible assessment contracts and fixtures; preserve old packet seals.
2. [x] Test and implement exact source/run/citation binding and quote existence checks.
3. [x] Test and implement bounded optional course-model semantic assessment with honest UNKNOWN fallback.
4. [x] Persist immutable assessment audits and integrate conservative policy-finding validation into baseline/result saving.
5. [x] Review, verify, update handoff/architecture/flow and commit locally. Do not push.

## Tried
- Contract tests first failed on missing assessment/proposal types, then passed. Integration tests reproduced unsupported policy READY, missing quote proposals, absent audits and missing service entry point (6 RED failures). Verifier/storage tests first failed on missing modules.
- Model proposals accept only evidence ID/quote; source identity is reconstructed and flags are recomputed. Location checks use the actual policy index and current run's ledger, not an unrelated matching ID.
- Semantic context includes complete same-section clauses already present in the run. Missing exceptions/context yields UNKNOWN without retrieval or truncation.
- Code review caught a stale pending-verification issue surviving successful support; fixed only that exact marker, retaining other gaps. Regression tests also caught non-text reply/malformed usage crashes and invalid deadline types; these now fail conservatively.
- Python review caught SUPPORTED despite absent usage. Added RED tests, then made unknown/malformed usage UNKNOWN, blocked later calls with unaccounted consumption, and required known usage in the SUPPORTED contract. Re-review approved.
- Baseline remains one-call. Its semantic client is absent; unverified policy assertions are removed from final findings but preserved with quotes, method/version/rationale and unresolved reasons in separate audits.

## Verification
- Before edits: **363 passed**. Final `uv run pytest -q` (offline/no sync, bytecode/cache writes disabled): **424 passed**. Adds 29 verifier tests, 14 persistence tests, 13 integration/budget tests, 2 contract guards and 3 shared fixtures.
- Location tests cover exact policy/version/page/chunk/section/source text, whitespace-only quote normalization, wrong/cross-run/unrelated IDs, absent quotes/citations, forged flags and unavailable/invalid source hashes. A real quote can verify its location while the fake semantic judge rejects the opposite conclusion.
- Semantic tests cover exception/ensuing-loss context, missing context, SUPPORTED/UNSUPPORTED/UNKNOWN, missing conditions, invalid/non-text replies, unavailable/timeout paths, zero/expired allowances, late replies, over-budget usage and unknown/malformed usage. No positive support survives missing accounting. Shared-batch tests verify consumed allowance and that unknown usage prevents a later call.
- Persistence checks cover restart, immutable replay/conflicts, changed assertion/source/scope rejection, exact saved-assessment requirements for claimed citation flags, and rejection of unsupported policy READY. Existing packet/result fields remain unchanged; old packet seals still verify. Legacy unsupported policy READY records fail revalidation rather than being promoted as trusted results.
- A fresh-process CLI smoke test with a synthetic fake policy recommendation returned NEEDS_INFORMATION, prompt `baseline-v3`, one model call, no final unsupported finding, and a reloaded audit with verified quote location but UNKNOWN semantic support. SQLite result equals JSON export. The actual saved Phase 2A packet also reloads unchanged.
- Standard-library `trace`: **125 targeted tests passed**; verifier 164/173 executable lines (**94.8%**), validation service 44/46 (**95.7%**), assessment store 88/96 (**91.7%**), baseline 157/160 (**98.1%**). These are module statement-execution figures, not branch or whole-project coverage.
- Code and Python reviews approved after fixes; database review approved (32 assessment/ledger tests); security review found no blocking issues (55 focused tests). Static-analysis tools were unavailable. `python -m pip_audit` was attempted but unavailable (`No module named pip_audit`). No dependencies or lockfile changes.
- **No live model calls, frozen workflows, dataset changes or pushes.** Semantic accuracy and independent human citation grading have not been demonstrated; fake-client tests prove control flow and binding behavior only.

## Reproduce

```bash
uv run pytest tests/test_verification.py tests/test_assessments.py tests/test_policy_validation.py -q
APP_PROFILE=test SQLITE_PATH=var/phase2d-smoke.sqlite3 uv run adjudicator baseline tests/fixtures/contracts/ClaimInput__structured_mismatch.json --fake-model
```

Expected: 56 focused tests pass. The canned fake CLI recommendation has no policy findings, so it creates no support audits; `tests/test_policy_validation.py` supplies quote-bearing synthetic recommendations to exercise the full CLI/audit path. Use `list_assessments` or `load_assessment` with returned case/run IDs to inspect persisted assessments. The optional `validate_policy_result` verifier requires an explicit client and remaining allowance; the baseline does not supply one.

## Pick-up notes
Next is 2E evidence safety/consistency, then 2F–2J workflow, budgets and trusted final outcomes. Human semantic grading remains part of final evaluation; model agreement is not independent proof.

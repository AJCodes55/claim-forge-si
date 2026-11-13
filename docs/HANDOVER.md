# Handover: read this first, every session

Living state of the project. Update it at the end of every session: overwrite stale lines, do not append a diary.
Last updated: 2026-11-12 · branch `main` · Phase 2 merged in PR #4 (`b015555`, private repo AJCodes55/claim-forge-si).

**Active branch:** none. `main` holds all merged work (Phase 2, PR #4). Branch rules: `AGENTS.md` "Branches".

## Current working agreement

Phase 2 is merged (PR #4). The 2026-11-11 "commit locally, do not push" rule for `feature/phase2-completion` has ended. Start Phase 3 on a new feature branch from current `main`. Ask the user before pushing; the user opens and merges PRs.
The global pre-push hook (`~/.codex/git-hooks/pre-push`) runs plain `pytest`; activate `.venv` first (`source .venv/bin/activate`) or the hook fails with `No module named 'adjudicator'`.

## Where things stand

| Area | State |
| --- | --- |
| Phase 1 (1A–1H + invoice gate + 1B sources + tax semantics) | DONE after F-004. 274 tests pass offline. |
| Weather terms | VALIDATED. Educational use + CC BY 4.0; attribute Open-Meteo. |
| Course model | VALIDATED. `response_format` json_object and json_schema both work; quota numbers UNKNOWN. |
| Labeled cases | DONE. Frozen v1.0. |
| Policy source | VALIDATED. Instructor-approved, private repo only. |
| Phase 2A policy index | DONE. Real-policy retrieval is the baseline default. 298 tests pass offline; live dev results/limitations in `docs/work/F-003-policy-index.md`. |
| Phase 2B evidence ledger | DONE. Scoped immutable SQLite evidence + packet/result persistence; 322 tests pass offline. `docs/work/F-005-evidence-ledger.md`. |
| Phase 2C questions / required checks | DONE. Trusted targeted retrieval + persistent revisioned checks; 363 tests pass offline. `docs/work/F-006-required-checks.md`. |
| Phase 2D citation support | DONE. Actual-source locations, optional bounded semantic assessment and immutable audits; 424 tests pass offline. `docs/work/F-007-citation-verification.md`. |
| Phase 2E evidence safety | DONE. Versioned bounded model views, source-bound quote restoration and explicit scoped shared exports; 461 tests pass offline. `docs/work/F-008-evidence-safety.md`. |
| Phase 2F execution states | DONE. Explicit transitions, confirmed-input service, atomic saved review gate and local human actions; 501 tests pass offline. `docs/work/F-009-execution-states.md`. |
| Phase 2G shared modes / choices | DONE. One engine, core weather for fixed/dynamic, scoped finite dynamic retrieval/clarification decisions; 537 tests pass offline. `docs/work/F-010-adaptive-choices.md`. |
| Phase 2H budget enforcement | DONE. One shared RunBudget, reserve-before-dispatch, shrinking deadlines, unknown-usage stop, partial results at review; 592 tests pass offline. `docs/work/F-011-budget-enforcement.md`. |
| Phase 2I outcome validation | DONE. Registry gate; M1/M2 in code; declarations saved at submission; citation checker in fixed/dynamic completes coverage/exclusions and enables M3; bounded correction. 621 tests pass offline. `docs/work/F-012-validation-and-stops.md`, `docs/work/F-013-policy-rules.md`. |
| Phase 2J stops | DONE. One weather retry within budget; `cancel_case` blocks late work. 609 tests pass offline. |

## In progress

Phase 2 (2A–2J) is complete and merged to `main` (PR #4). Next: Phase 3 (PII handling, injection defenses, durable recovery) on a new branch. Live dev pass 9 (D-047): no false flags, 12/12 valid replies, 7/12 labels match (all NEEDS_INFORMATION + M1/M2); READY is not reached live and DEV-011 M3 is missed, which are measured quality limits for Phase 5 (details in F-013). The PLAN 2J "explicit escalation" stop is deliberately not built (D-048). Local `.env` may still set MAX_TOKENS=12000; update it to 36000 by hand. CLI `investigate` (alias of `baseline`) accepts `--mode`, `--weather-mode` and `--declarations`; it persists intake/run/review state and rejects duplicate case IDs. `--fake-model` does not disable live weather; use REPLAYED for offline work. `case-state` inspects the private state; `review` applies an explicit human action; `scripts/token_fit.py` repeats the live dev measurement. Private canonical packet/result output remains raw; use `export-evidence` for masked shared views.

## Design changes from the Phase 2I live passes (read before touching prompts, checks or settings)

Settings and rules changed after nine live dev passes. Summary table: `docs/ARCHITECTURE.md` "Live model calibration". Reasoning: D-038 to D-048. Raw results: `docs/work/F-013-policy-rules.md`.
- Settings: `MAX_TOKENS` 36,000; output caps 8,000; `COURSE_LLM_REASONING_EFFORT=low`.
- Prompts: recommendation `baseline-v8`, checker `policy-support-v6`. Any prompt change needs a new live pass on dev cases.
- Citation checker: fixed/dynamic only, coverage/exclusion findings only, fixed assertions for exclusion categories.
- Quote matching: ignores PDF line-break hyphens and copied JSON escapes; rebinds only to a single exact match.
- M3: needs checker support and an excluded-cause term in the narrative.

## Known broken or incomplete (by design, until a later phase)

1. Default baseline now retrieves real policy excerpts. `--chunks` remains an explicit unverified-source fixture override. The evidence ledger now resolves references after restart; the required-check registry now persists status/revisions/questions; citation location/support assessment is now available, but complete policy-check criteria and registry-to-outcome enforcement remain later Phase 2 work.
2. M1 (arithmetic > $1.00) and M2 run in code with trusted `rule-m1` / `rule-m2` findings; M2 uses submitted declarations; M3 needs a SUPPORTED checker assessment (fixed/dynamic only). READY needs all six checks proven, so the baseline cannot reach it. Live, one recommendation call alone (~8,350 input + up to 8,000 output) exceeds 12,000; measured in F-013. The checker is a fallible model judgment; final evaluation needs human citation grading.
3. All three modes are implemented. Fixed/dynamic add the same core weather; dynamic uses one finite code-defined pass for explicit policy/invoice/weather gaps. Global call/token/time reservations are enforced in 2H (output caps only; no proven total-token ceiling). Weather gets one retry and `cancel_case` exists (2J); CLI/HTTP cancel is Phase 4.
4. Phase 2E masks trusted exact identifier configuration plus recognizable email/US-phone patterns at model/shared boundaries. Full PII detection remains Phase 3; unconfigured names and addresses are not detected. Only synthetic, pre-sanitized inputs may be sent to the model.
5. `weather_injection` (CORE-18, ATK-15) needs the Phase 4 evaluation harness to simulate a TIMEOUT.
6. Course model quota/rate numbers are unpublished; treat HTTP 429 as RATE_LIMITED and run frozen eval on one key.
7. Historical live Phase 2A smoke pass (`baseline-v1`): 5/12 model replies failed schema validation; another reply had an invalid evidence ID (finding dropped). Do not claim reliable live recommendations or full SRS-compliant outcomes. Investigate as part of bounded validation/correction in Phase 2; failures were preserved without retries. Current prompt `baseline-v4` has not been live-evaluated.
8. The baseline preserves one-call behavior: quote locations can verify, but its semantic support stays UNKNOWN and policy conclusions are removed with audit/unresolved reasons. Optional model support is fallible; human citation grading remains final-evaluation work. Unknown usage prevents SUPPORTED and stops subsequent verifier calls; total-token ceilings remain unproven (2H reserves output tokens only).

9. Dependency vulnerability audit is unverified: `pip_audit` is not installed. Phase 2E–2G added no dependencies; no live model or semantic accuracy checks were run.

10. Request-more-evidence records INVESTIGATING/question but does not dispatch follow-up calls; remaining 2H–2J/recovery work must use a fresh execution/result strategy without overwriting the old immutable run. A process crash may leave INVESTIGATING; no automatic recovery/lease is implemented. `cancel_case` stops a live run (2J); budgets are not yet durable across a crash (Phase 3). Initial-run dynamic choices are implemented and saved separately from source evidence; old runs cannot be redispatched as recovery.

11. Explicit escalation stop (PLAN 2J) is not implemented, by decision D-048. A run stops on completed checks, budget exhaustion, model failure or cancellation, and every result already goes to human review.

## Avoid

- Running any workflow on `core_cases.json` / `attack_cases.json` outside the Phase 4 harness (spoils the frozen set).
- Editing any file listed in `data/cases/FREEZE.json` (test fails on purpose; needs a new dataset version).
- Printing or committing `.env`. See `docs/CONSTRAINTS.md` for the full list.

## Session-start checklist

1. Follow `AGENTS.md` git sync and branch steps: fetch, run `git branch -a --no-merged origin/main`, and continue the "Active branch" above instead of creating a new one if it is unmerged.
2. Read this file, then `docs/CONSTRAINTS.md`. Skim `docs/ARCHITECTURE.md` / `docs/FLOW.md` for the area you will touch.
3. Open or create the work file in `docs/work/` for the task.
4. Run `uv run pytest -q` before changing code; it must be green.

## Session-end checklist

1. Update this file (Active branch line, state table, in progress, broken).
2. Add any new decision to `docs/DECISIONS.md`; update `docs/FLOW.md` if a call path changed.
3. Close out the `docs/work/` file with verification evidence.

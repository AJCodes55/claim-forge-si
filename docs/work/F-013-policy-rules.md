# F-013: Phase 2I policy rules: declarations, citation checker, M2/M3

Status: DONE (local commit only) · Owner: Kiro · Started: 2026-11-12 · Completed: 2026-11-12 · Rollback point: `8f5179a`
Plan reference: PLAN 2I and "Phase 2 Finding and outcome validation gate"; SRS FR03, FR09, FR17; labeling guidelines C2–C5, M2, M3

## Team decisions (2026-11-12)
- Declarations are a separate record saved when the claim is submitted (not a ClaimInput field).
- Option A: fixed and dynamic modes run the citation checker on the shared budget; the baseline stays one call.

## Scope
- `PolicyDeclarations` contract, `declarations` table, `submit_claim(..., declarations)`, `load_declarations`, CLI `--declarations`.
- Packet evidence `ev_decl` (kind DECLARATIONS) shared by all modes.
- C3 POLICY_PERIOD and C5 POLICY_DEDUCTIBLE are code checks: exact clause retrieved + declarations present (+ deductible amount for C5).
- M2 in code: incident local date outside the declared period, both ends inclusive; trusted `rule-m2` finding.
- C2 POLICY_COVERAGE / C4 POLICY_EXCLUSIONS become SATISFIED only from saved SUPPORTED checker assessments whose citations cover every section the check retrieved. New category NO_EXCLUSION; EXCLUSION means the facts state an excluded cause.
- M3: a SUPPORTED EXCLUSION finding flags the case.
- Retrieval adds the rest of each selected section (same caps) so the checker gets complete clauses.
- Prompt `baseline-v5` describes the categories.
Out of scope: amending declarations after submission; live accuracy of the checker.

## Steps
1. [x] Contract, table, intake, CLI.
2. [x] Packet evidence, ledger seed, M2 and outcome precedence.
3. [x] Registry rules for policy checks.
4. [x] Checker wiring, check completion, M3, section completion.
5. [x] Tests, dev-case sanity pass, docs, local commit.

## Tried
- First wired the checker only for COVERAGE/EXCLUSION/NO_EXCLUSION findings. That broke existing verifier tests that check DEDUCTIBLE findings, and an unverified deductible finding would add an unresolved issue anyway. Reverted: every policy finding is checked within budget.
- Without section completion, Exclusions A had 2 of 3 chunks, so the checker would always answer UNKNOWN for exclusions. A mutation run (completion disabled) makes the READY test fail.
- A mutation run removing the "cite every retrieved section" rule makes the partial NO_EXCLUSION test fail.
- Runs without a registry made the new completion step raise; it now skips them (they are reported as unrecorded gaps).

## Verification
- `uv run pytest -q` → 621 passed offline. New `tests/test_policy_rules.py` (12): READY in fixed mode with all six checks proven (3 model calls); baseline makes 1 call and stays NEEDS_INFORMATION; partial NO_EXCLUSION stays open; UNSUPPORTED coverage stays open; supported EXCLUSION flags M3; UNKNOWN exclusion does not flag; M2 flags in baseline with `rule-m2`; inclusive end date; missing declarations; undeclared deductible; registry rejects forged coverage SATISFIED; declarations validated and case-bound.
- Dev-case sanity pass (baseline, fake model with no findings, real policy index; 10 structured cases, 2 PDF cases skipped): M1 (DEV-009) and M2 (DEV-010) flag; DEV-006 deductible UNRESOLVED (label C5); all others NEEDS_INFORMATION as expected without the checker. DEV-011 (M3) needs a real checker call, so it cannot flag here.
- CLI smoke: `--declarations` with an out-of-period declaration → FLAGGED with `rule-m2`, prompt `baseline-v5`.
- Not run: live model. `baseline-v5` and the checker prompt are not live-evaluated.

## Live token-fit pass (2026-11-12)
`uv run python scripts/token_fit.py` on all 12 dev cases, DYNAMIC mode, replayed weather, temporary budget 60,000 tokens / 600 s, served model `gpt-5-nano-2025-08-07`. Output in gitignored `var/token-fit-20261112-145028/` (DEV-001) and `var/token-fit-20261112-145140/` (the other 11).
- 23 calls, 282,519 reported tokens; every case finished within 120 s of active time (24–53 s).
- **Fits 12,000: 0 of 12.** The recommendation prompt alone is 8,259–8,369 input tokens; with the 4,000 output cap one call totals about 12,350.
- **The real problem is hidden reasoning:** 20 of 23 calls used the entire 4,000-token output cap on reasoning and returned no visible answer, so the schema check failed. 11 cases needed the correction call; 8 of those failed again. Only DEV-004, DEV-009 and DEV-012 produced valid JSON.
- The checker never ran: the three valid replies made no policy findings with citations (each had a citation that failed binding), so coverage/exclusions stayed open everywhere.
- Outcomes: 7 of 12 match labels, all through code rules (M1/M2, open checks). No READY case reached READY; DEV-011 (M3) was not flagged.
- Next decision: the output cap and reasoning effort, not only MAX_TOKENS. Options: request lower reasoning effort (needs a one-call test that the gateway accepts it), raise the output cap, shrink the prompt, or raise MAX_TOKENS.

## Live pass 2: output caps raised to 8,000 (2026-11-12)
Recommendation and checker `MAX_OUTPUT_TOKENS` 4,000/2,000 → 8,000 (D-040). Same script, budget 100,000 / 600 s. A 15:14 attempt failed with HTTP 401 on every call (old key); rerun after the key was replaced. Output: `var/token-fit-20261112-162240/`.
- 20 calls, 275,306 tokens. 9 of 20 calls still used the full 8,000 cap on hidden reasoning (was 20 of 23 at 4,000).
- Schema-valid final replies: 6 of 12 (was 3 of 12). 6 cases needed the correction; 5 still ended MODEL_INVALID_OUTPUT. DEV-004 got HTTP 400 BAD_REQUEST after 47 s (cause unknown; status codes only are logged).
- Tokens per case: 12,112–32,777. Cases that would fit: 12k 0, 24k 5, 36k 11, 48k 11, 64k 11 (DEV-004 has unknown usage, so it never fits). A run with one recommendation is ~12–21k; with a correction ~32k.
- Time: every case under 120 s (19–101 s), but DEV-002/003 at ~100 s leave little room for checker calls.
- Checker: ran twice (DEV-008, DEV-011), both UNKNOWN; prompts were only 935–2,177 tokens. Coverage/exclusions stayed open in all cases, so no READY.
- **New main blocker: citation binding.** Valid replies' policy citations failed with "citation does not reference its policy evidence" (cited ID missing from the finding's `evidence_ids`) and "does not uniquely match its masked source" (quote not exact). Without bound citations the checker has nothing to verify.
- Outcomes: 7 of 12 match labels, all from code rules again.
- **Consequence:** at the default MAX_TOKENS 12,000, one recommendation call (~8,350 + up to 8,000) now always reports over the limit, so default live runs end BUDGET_TOKENS_EXHAUSTED with a partial result. Raising MAX_TOKENS (≥ 36,000 covers 11 of 12 here) is a team decision.

## Live pass 3: MAX_TOKENS 36,000, citation binding, prompt baseline-v6 (2026-11-12)
Changes (D-041): MAX_TOKENS default 36,000; a bound citation's passage is added to the finding's `evidence_ids` (a failed quote is not); prompt states the quote rules. Output: `var/token-fit-20261112-165248/`.
- 26 calls, 342,184 tokens, no transport errors. 13 of 26 calls still used the full 8,000 cap on reasoning.
- Valid final replies 7 of 12 (pass 2: 6). Fit: 36k 11 of 12 (DEV-005 needs 36,449), 48k 12 of 12. All cases under 120 s, but DEV-009/011 took 109–116 s.
- Citation errors fell to 1 missing-reference + 2 inexact-quote. The checker ran 7 times (pass 2: 2): 1 SUPPORTED (DEV-006 coverage → POLICY_COVERAGE SATISFIED, the first live satisfied semantic check), 6 UNKNOWN.
- Why UNKNOWN: (a) coverage judgments asked whether exclusions apply, which is a separate check (C4); (b) the checker does not see the declarations, so period/deductible findings stay UNKNOWN; (c) it was also called for ARITHMETIC/INFO_GAP/INCONSISTENCY findings that cited policy text, which spends calls on findings no check uses.
- The model made no NO_EXCLUSION findings, so POLICY_EXCLUSIONS never completed and no case reached READY. Outcomes 7 of 12 match labels, again from code rules.

## Pick-up notes
- Candidate next fixes (not done): tell the checker to judge only the cited assertion (coverage ≠ exclusions); run it only for COVERAGE/NO_EXCLUSION/EXCLUSION; prompt the recommender to always make one NO_EXCLUSION or EXCLUSION finding; consider `reasoning_effort` low.
- Token budget risk: the 12,000 allowance counts input tokens. A live recommendation plus two checker calls with full sections may not fit, so READY may stay unreachable live at the default. Measure on dev cases before the freeze; changing MAX_TOKENS is a team decision.
- Declarations cannot be amended after submission.

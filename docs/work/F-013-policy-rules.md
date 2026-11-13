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

## Live pass 4: checker scope, checker only for coverage/exclusion, required exclusion finding (2026-11-12)
Changes (D-042): checker prompt `policy-support-v3` judges only the given assertion; other policy findings get a location-only audit and are removed with a validation note; prompt `baseline-v7` requires exactly one EXCLUSION or NO_EXCLUSION finding. Output: `var/token-fit-20261112-210159/`.
- 27 calls, 359,423 tokens; fit at 36k 12 of 12; all under 120 s (DEV-001 116 s).
- Valid final replies fell to 4 of 12 (pass 3: 7); 16 of 27 calls used the full 8,000 cap on reasoning. The longer prompt may cost more reasoning; 12 cases is too few to separate this from run-to-run noise.
- When the recommendation was valid, it now always made an exclusion-type finding (3 NO_EXCLUSION, 1 EXCLUSION). The checker ran 7 times, only on COVERAGE/NO_EXCLUSION/EXCLUSION; all 7 UNKNOWN; no check completed; no READY.
- Why UNKNOWN: every NO_EXCLUSION cited only one exclusion clause (the prompt asks for three); coverage judgments still asked for exclusion proof despite the scope instruction, and asked for wind to be a "listed peril", which misreads the HO-3 open-perils insuring clause.
- Outcomes 7 of 12 match labels, from code rules.

## Live pass 5: reasoning_effort low (2026-11-12)
Change (D-043): new setting `COURSE_LLM_REASONING_EFFORT`, default `low`, sent as `reasoning_effort`; the gateway accepts it. Output: `var/token-fit-20261112-214028/`.
- 28 calls, 203,821 tokens (pass 4: 359,423). No call hit the 8,000 cap; reasoning used 64–2,368 tokens per call.
- **Valid final replies 12 of 12** (pass 4: 4). 4 cases still used the correction call, and it succeeded every time.
- Active time 11–29 s per case (pass 4: up to 116 s). Fit: 12k 2, 24k 10, 36k 12 of 12.
- Checker ran 12 times: 1 SUPPORTED (DEV-009 coverage), 11 UNKNOWN. Coverage answers still ask for wind to be a named peril (misreads HO-3 open perils) or for exclusion proof; one NO_EXCLUSION cited all three sections and was still UNKNOWN. No exclusions check completed; no READY.
- Outcomes 7 of 12 match labels, from code rules.

## Live pass 6: HO-3 open perils + one finding per exclusion clause (2026-11-12)
Changes (D-044): checker `policy-support-v4` is told Coverage A is open perils and that an exclusion assertion concerns only its cited clause; prompt `baseline-v8` asks for exactly three exclusion findings, one per clause; only supported NO_EXCLUSION findings complete C4. Output: `var/token-fit-20261112-215459/`.
- 31 calls, 173,671 tokens, 10–16k per case, 12–22 s per case; valid final replies 12 of 12; fit 24k 12 of 12.
- **Coverage now works:** 6 of 9 checked COVERAGE findings SUPPORTED; POLICY_COVERAGE SATISFIED in 6 cases (pass 5: 1).
- **Outcomes 8 of 12** match labels (pass 5: 7). DEV-011 is now FLAGGED through M3 from a supported EXCLUSION finding: the first live M3 flag.
- Exclusions never completed. 19 of 24 exclusion findings never reached the checker because none of their quotes bound: 22 citations failed "does not uniquely match its masked source" and 12 findings ended with no citations. Likely cause (not confirmed): the policy text has PDF line-break hyphens such as "indi-", and the model rejoins words when quoting. The model also used EXCLUSION for clauses that do not apply; the checker correctly answered UNSUPPORTED for 2 of those.
- No READY yet; the READY cases now fail only on POLICY_EXCLUSIONS (and DEV-001/002 on coverage).

## Live pass 7: ignore PDF line-break hyphens in quote matching (2026-11-12)
Change (D-045): `resolve_quote` drops a hyphen at a source line end ("indi-\nrectly") and the same break in a quote ("indi- rectly") before exact matching; the stored citation keeps the raw source characters. Output: `var/token-fit-20261112-222006/`, plus a 3-case debug run with saved replies (`--save-replies`) in `var/token-fit-20261112-223306/`.
- 33 calls, 178,222 tokens, 12–16k per case, 18–27 s; 12 of 12 valid replies.
- Quote failures did not fall (22 inexact, 11 findings without citations). The hyphen fix works offline on real policy text, but the debug replies show two larger causes:
  1. **Escaped text:** the prompt shows evidence as JSON, so policy line breaks appear as `\n` and quotes as `\"`. The model copies those escapes literally into its quotes ("loss to\nproperty"), which never match.
  2. **Wrong evidence ID:** the model quotes a real clause (Exclusions B) but cites the ID of a neighbouring excerpt (Exclusions A).
- **Defect found: false M3 flags.** DEV-003 and DEV-004 (labeled READY) were FLAGGED. The model labeled findings EXCLUSION whose summaries say neglect does *not* apply; the checker correctly supported that summary, and code then read the EXCLUSION category as "excluded cause stated" and fired M3. DEV-011's flag also rests on a neglect-definition finding, not its labeled wear-and-tear cause. M3 must not fire from the category alone. Release-blocking per PLAN 4J (unsupported material finding); not yet fixed.
- Coverage SATISFIED in 8 cases. Labels matched 8 of 12, but one of those (DEV-011) is right for the wrong reason.

## Live pass 8: fixed exclusion assertions, escape undo, quote rebinding (2026-11-12)
Changes (D-046): checker `policy-support-v5` judges a trusted sentence built from EXCLUSION/NO_EXCLUSION, not the model summary; quotes have copied JSON escapes undone before matching; a quote that fails under its cited ID is rebound to the only policy excerpt in the run that contains it. Output: `var/token-fit-20261112-224602/` (9 of 12 cases hit gateway UNAVAILABLE errors mid-run) and the rerun of those 9 in `var/token-fit-20261112-225019/`; combined below.
- 40 calls, 191,277 tokens, 12–20k per case, 25–106 s per case (more checker calls; DEV-007 at 106 s is near the 120 s limit). 12 of 12 valid replies; fit 36k 12 of 12.
- Citations: 7 rebound by exact match, 16 still inexact (pass 7: 22), 9 findings without citations.
- Fixed assertions worked for DEV-003/004: no false flag there now.
- **False M3 flags remain, new cause:** DEV-001 (READY), DEV-005 and DEV-008 (NEEDS_INFORMATION) were FLAGGED. Every false SUPPORTED EXCLUSION cites the Exclusions B section, which contains B.1 Weather Conditions. The checker reads it as "weather is excluded" and treats wind as weather, although B.1 applies only when weather combines with a cause excluded in Section A. DEV-011 (real M3) was not flagged.
- Labels matched 5 of 12 (pass 7: 8, one for the wrong reason). Still release-blocking.
- No dev narrative except DEV-011 contains an excluded-cause term from `retrieval.questions.EXCLUSION_FACTS` (wear, tear, deterioration, leak, neglect, faulty, workmanship, defective).

## Live pass 9: M3 narrative guard + B.1 checker guidance (2026-11-12)
Changes (D-047): M3 fires only when checker support and an excluded-cause term in the narrative (`retrieval.questions.EXCLUSION_FACTS`) agree; a blocked M3 is noted in validation errors. Checker `policy-support-v6` states that wind is not an excluded cause and B.1 applies only with a Section A cause. Output: `var/token-fit-20261112-232201/`.
- 41 calls, 195,823 tokens, 13–21k per case, 17–53 s per case; 12 of 12 valid replies; fit 36k 12 of 12; no gateway errors.
- **No false flags.** The checker now answers UNSUPPORTED for wind under the weather exclusion (13 EXCLUSION findings UNSUPPORTED). The guard was not needed in this run (0 blocked); it remains as a deterministic backstop.
- Labels matched 7 of 12: all NEEDS_INFORMATION cases and the M1/M2 flags. Misses: the 4 READY cases (exclusions never complete) and DEV-011 (M3 not flagged: the model filed its EXCLUSION findings on the neglect and weather clauses, not wear and tear).
- Coverage SATISFIED in 7 cases. Citation failures: 17 inexact quotes, 10 findings without citations, 7 rebound.

## Pick-up notes
- Remaining quality gaps (Phase 5 measurement, not Phase 2 build items): READY is not reached live because the three NO_EXCLUSION findings rarely all bind and get SUPPORTED; DEV-011's real M3 is missed. One run of 12 cases; repeat before drawing conclusions.
- Token budget risk: the 12,000 allowance counts input tokens. A live recommendation plus two checker calls with full sections may not fit, so READY may stay unreachable live at the default. Measure on dev cases before the freeze; changing MAX_TOKENS is a team decision.
- Declarations cannot be amended after submission.

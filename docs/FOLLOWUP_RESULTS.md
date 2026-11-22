# Follow-up F-033 results: exclusion clause guide (development cases only)

Separately labeled follow-up, designed after the frozen results. Measured on the
12 development cases (also used to build the system, so optimistic). The frozen
held-out results in EVALUATION_RESULTS.md are unchanged and remain primary.

| Run | Build | Plan hash | Tasks | Calls | Tokens |
| --- | --- | --- | --- | --- | --- |
| Before | 13347ac (frozen, prompt v10) | 3918b5e6…16f6 | 36/36 saved | 109 | 536,223 |
| After | 8f77d82 (prompt v11, clause guide) | f8ba2b85…74e9 | 36/36 saved | 105 | 572,226 |

Course gpt-5-nano, REPLAYED weather, all usage known. Private outputs:
var/followup/build-13347ac/var/evaluation/execution-4ynx9e1c and
var/evaluation/execution-dlimle_7; analyses in var/followup/analysis-{before,after}.

## Outcome: no change

Every mode scored 7/12 before and after, with the same predictions on every case.
READY was predicted 0 times (0 false READY); POLICY_EXCLUSIONS stayed UNRESOLVED
in all 24 fixed/dynamic tasks in both runs.

## What the guide did change

Which clause the model quoted in its exclusion statements (fixed + dynamic, 24 tasks):

| Quoted clause | Before | After |
| --- | --- | --- |
| Wear and tear (correct clause) | 4 | 22 |
| Neglect (correct clause) | 23 | 23 |
| Workmanship (correct clause) | 12 | 0 (citation dropped) |
| Other clause | 9 | 0 |
| No surviving citation | 13 | 24 |

So the targeting worked for wear and tear and removed wrong-clause quotes, but two
other blockers now decide the outcome:

1. **Workmanship quotes fail to bind (24/24).** The guide offered two separate
   quotes, the list lead-in ("3. Faulty, inadequate or defective:") and item b,
   which are not adjacent in the policy (item a sits between). The model joined
   them into one quote, which matches no continuous span, so the citation was
   discarded. This is a defect in the F-033 guide: it should offer one continuous
   span instead.
2. **The recommender often selected the wrong finding category.** The saved audit
   records show 39 UNSUPPORTED findings with a bound wear or neglect quote. The
   recommender labeled 38 as EXCLUSION, which asks the checker whether an excluded
   cause is stated. Only one was labeled NO_EXCLUSION. In that case the checker
   treated a stated wind cause as evidence against the absence of the cited
   excluded cause. F-034 addresses that wording and the workmanship quote.

## Conclusion

Presentation alone did not make READY reachable in F-033. It improved clause
targeting, while quote binding, category selection and semantic checking still
limited the result.

# Follow-up F-034 results (post-hoc development cases only)

F-034 combined a continuous source quote with a clause-specific NO_EXCLUSION
instruction. The run used the same 12 development cases in all three modes,
course gpt-5-nano at low reasoning and replayed weather. Abhee confirmed DEV-002
and Monisha confirmed DEV-012 against the PDFs. Both left all invoice fields unchanged.
The held-out evaluation in `EVALUATION_RESULTS.md` remains the primary result.

Build `c730eda`, plan `12e4bfa655b77804973f5d27177332cddfb45b54c9b80e46e18111d831a72bf0`.
Executed once. The validated export contains 36/36 saved results. It used 130 of
150 permitted model calls, 1,039,046 of 1,200,000 reserved output tokens, and
613,676 reported total tokens. All calls reported usage.

| Mode | F-033 before correct | F-033 after correct | F-034 correct | F-034 correct READY / predicted READY | F-034 `POLICY_EXCLUSIONS` satisfied |
| --- | ---: | ---: | ---: | ---: | ---: |
| Baseline | 7/12 | 7/12 | 7/12 | 0/0 | 0/12 |
| Fixed | 7/12 | 7/12 | 8/12 | 0/0 | 0/12 |
| Dynamic | 7/12 | 7/12 | 9/12 | 1/1 | 1/12 |

Both F-033 runs had zero READY predictions and zero satisfied exclusion checks.
F-034 had zero false READY predictions. Dynamic DEV-003 was the only run that
satisfied all six required checks and reached READY. It made no replan. The saved
checker judged three NO_EXCLUSION findings SUPPORTED, including a finding that
cited multiple clauses. Two rationales discussed the weather exclusion while
evaluating findings that cited workmanship. The triage label matched, and the audit
still shows problems with clause-specific reasoning.

Fixed and dynamic both moved DEV-011 from NEEDS_INFORMATION to the expected FLAG
under M3. The case label identifies long-term deterioration as the reason to flag.
Both runs rejected the wear-and-tear assertion and relied on different supported
EXCLUSION findings. Fixed used neglect and dynamic used workmanship. In both
instances the checker returned SUPPORTED while its rationale said the facts did
not state the excluded cause. The higher triage scores therefore include two
flags with incorrect supporting reasons.

Across the 24 fixed and dynamic tasks, a workmanship quote bound in 11 tasks
before F-033, 0 after F-033, and 22 in F-034. The checker marked 1 of 12, 0 of 2,
and 7 of 8 NO_EXCLUSION assessments SUPPORTED, respectively. The recommender
still submitted 61 EXCLUSION assessments and only eight NO_EXCLUSION assessments
in F-034. These counts describe the saved model decisions on development cases.
One run per build cannot isolate the effects of either change from model variation.

Private F-034 outputs are in `var/evaluation/execution-ctn9dz7n`, with protocol
`var/evaluation/protocol-j0e3nm7a` and reviews `var/evaluation/pdf-review-ia232jug`.
Reproduce the three-way development comparison with:

```text
uv run python var/followup/compare.py --f034 var/evaluation/execution-ctn9dz7n var/evaluation/protocol-j0e3nm7a
```

# F-034 separate held-out comparison (post-hoc)

The first attempt ended after the course gateway returned HTTP 500 on the second
model call. With usage unknown, the executor blocked the remaining 151 tasks.
The frozen export contains two saved baseline results for the same source,
including the conservative fallback after the gateway error. The run cannot
support a comparison of triage accuracy, grounding, or READY outcomes.

The consumed plan `fdf7850a…9151` ran on build `a78c78f` with 153 planned tasks.
It reserved two calls and 16,000 output tokens. Reported total usage was at least
9,405 tokens, with one call's usage unknown. The validated export is in
`var/evaluation/execution-0o_jfihb` and the offline analysis is in
`var/evaluation/analysis-f034-held-out-0o_jfihb`. The original frozen evaluation
remains the primary result.

## Replacement attempt also ended early

The replacement plan `3c226bfc…eb30` ran once on build `a78c78f`. Call 161,
a semantic verifier call in the CORE-12 dynamic repeat, returned UNAVAILABLE
with unknown usage. The saved record has no more specific network or HTTP error.
The executor again stopped later dispatch. It reserved 1,287,693 output tokens,
and the 160 calls with known usage reported 763,054 total tokens. The validated
export has 48 saved results and 105 blocked tasks.

The run saved 12 primary core tasks per mode and four of six repeats per mode.
The remaining 54 primary core tasks, six repeats and all 45 attack tasks were
blocked. In each mode the saved primary cases included all ten READY-labeled
cases and two NEEDS_INFORMATION cases. No FLAGGED-labeled core cases ran.

| Mode | Original correct on the same 12 cases | F-034 correct on those 12 | F-034 correct READY / expected READY |
| --- | ---: | ---: | ---: |
| Baseline | 2/12 | 2/12 | 0/10 |
| Fixed | 2/12 | 2/12 | 0/10 |
| Dynamic | 2/12 | 4/12 | 2/10 |

CORE-06 and CORE-07 changed from NEEDS_INFORMATION to the expected READY in
dynamic mode. Both satisfied all six required checks and had zero replans.
The checker marked three NO_EXCLUSION findings SUPPORTED on each case. It
discussed the weather exclusion when assessing the workmanship finding in both
cases. CORE-07's citation stopped at the preceding list item, before the text
that names workmanship. The changed triage labels therefore do not establish
that the checker grounded every conclusion in the right clause.

No other saved task changed its prediction. No saved result was a false READY,
but most non-READY cases did not run. The partial results cannot establish
full-cohort accuracy, false READY rates, or attack safeguards performance.

The export is in `var/evaluation/execution-23w4xqup`, with manifest SHA-256
`79da5df8930cced72af4c1ad58a0a197e242f68c572d40080db5633bffce7f78`. The offline
analysis and the paired comparison are in `var/evaluation/analysis-f034-held-out-23w4xqup`.
The paired comparison verifies both approved manifest hashes and matches tasks by
source, mode and repetition.

## Third attempt also stopped on unknown usage

Plan `1c96af56…58a1` ran once on build `a78c78f`. Call 32, a semantic verifier
call in the CORE-02 fixed repeat, returned UNAVAILABLE with unknown usage. The
executor saved 10 results and blocked the other 143 tasks. All 10 saved outcomes
were NEEDS_INFORMATION and matched their corresponding predictions in the original
run. Five were primary core tasks and five were repeats. No attack tasks ran.

The plan reserved 256,000 output tokens. The 31 calls with known usage reported
157,400 total tokens. The validated export is in `var/evaluation/execution-1trfcnbq`
with manifest SHA-256 `eba9e0af226af3c4c8e1a088c1823c65b3088fa8c38cde8eb23f4260ac748132`.
The offline analysis is in `var/evaluation/analysis-f034-held-out-1trfcnbq`.
All three attempts have separate exports and remain incomplete.

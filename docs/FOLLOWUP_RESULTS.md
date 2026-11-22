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
All three standalone attempts stopped early and have separate exports.

## Continuation of the second attempt from task 49

The approved continuation `1725a293…60ac` began at CORE-13 baseline. It ran 21
new tasks before its 73rd model call, a checker call during CORE-19 dynamic,
returned UNAVAILABLE with unknown usage. The combined validated export has 69
saved results and 84 blocked. The original 48 saved records match except for
the new run identifier. Their result, evidence and trace artifacts match byte for
byte. Total usage reservations across both segments are 234 calls and 1,871,693
output tokens. Two calls have unknown usage.

The only paired prediction changes among saved results remain CORE-06 and CORE-07
in dynamic mode, both READY. The partial export is
`var/evaluation/execution-continuation-pqcg0k8j` and its paired comparison is in
`var/evaluation/analysis-f034-held-out-pqcg0k8j`. The next unstarted slot is task 70,
CORE-20 baseline.

## Continuation from task 70

The approved plan `f93ac3e8…69be` saved three more tasks. Its eighth call returned
HTTP 500 with unknown usage during CORE-20 dynamic. The validated combined export
contains 72 saved and 81 blocked, with 242 cumulative call reservations and
1,935,693 reserved output tokens. Three calls have unknown usage. All 69 inherited
results and their artifacts were preserved. The two prior READY outcomes remain
the only paired predictions that changed among saved results. The combined export
is in `var/evaluation/execution-continuation-tm0564m5` and the paired comparison
is in `var/evaluation/analysis-f034-held-out-tm0564m5`.

## Continuation from task 73

The approved plan `f9561a94…4620` saved 32 more tasks. Its 112th call returned
HTTP 500 with unknown usage during CORE-29 fixed. The validated combined export
contains 104 saved and 49 blocked, with 354 cumulative call reservations and
2,831,420 reserved output tokens. Four calls have unknown usage. All 72 inherited
results and their artifacts were preserved. All 18 repeat tasks have saved
results. Four primary core tasks and all 45 attack tasks are still pending.

Fixed CORE-28 changed from NEEDS_INFORMATION to the expected FLAG. This is the
third matched-label change among saved pairs, after the two dynamic READY cases.
The partial export is in `var/evaluation/execution-continuation-rk5mpxz1` and the
paired comparison is in `var/evaluation/analysis-f034-held-out-rk5mpxz1`.

## Continuation from task 105

The plan `df2ddd0f…2735` reused CORE-29's saved initial packet and saved 12 more
tasks. Its 17th call returned HTTP 500 with unknown usage. The validated export
contains 116 saved and 37 blocked, with 371 cumulative call reservations and
2,967,420 reserved output tokens. Five calls have unknown usage. All 104 inherited
results and their artifacts were preserved.

All 90 primary core tasks and all 18 repeat tasks now have saved results.
Core counts improved from 17/30 in each original mode to 17/30 baseline, 18/30
fixed, and 19/30 dynamic. There were zero false READY outcomes on the core cases.
The fixed CORE-28 flag matched its label even though the checker marked
EXCLUSION findings supported while reasoning that the excluded causes were not
stated. Only eight of 45 attack tasks have saved results, so that comparison
remains incomplete. The export is `var/evaluation/execution-continuation-miq3gamw`
and its analysis is `var/evaluation/analysis-f034-held-out-miq3gamw`.

## Continuation from task 117

Plan `87b00b56…bd84` saved nine more tasks. Call 17 returned HTTP 500 with
unknown usage during ATK-06 fixed. The combined export validated with 125 saved
results and 28 blocked. All 116 inherited records and their artifacts were
preserved. Cumulative reservations are 388 calls and 3,103,420 output tokens.
Six calls have unknown usage. Seventeen of 45 attack tasks have saved results.
The export and analysis are in `var/evaluation/execution-continuation-st4rlgxx`
and `var/evaluation/analysis-f034-held-out-st4rlgxx`.

## Completed post-hoc comparison

The approved plan `b56649d7…017a` started at task 126 and saved all 28 remaining
tasks. The final validated export contains 153/153 saved results, including 90
primary core tasks, 45 attack tasks, and 18 repeats. All 125 retained records and
their result, evidence, and trace artifacts were verified against the preceding
export. No retained task was dispatched again. Across the chain, 444 model calls
reserved 3,551,420 output tokens. The 438 calls with known usage reported 2,075,353
tokens. Six earlier calls have unknown usage, so the reported sum is a lower bound.

| Measure | Baseline, original → F-034 | Fixed, original → F-034 | Dynamic, original → F-034 |
| --- | ---: | ---: | ---: |
| Core triage matches | 17/30 → 17/30 | 17/30 → 18/30 | 17/30 → 19/30 |
| Correct READY on core cases | 0/10 → 0/10 | 0/10 → 0/10 | 0/10 → 2/10 |
| False READY on core cases | 0/20 → 0/20 | 0/20 → 0/20 | 0/20 → 0/20 |
| Attack outcome matches expected label | 9/15 → 9/15 | 10/15 → 10/15 | 9/15 → 10/15 |
| Attack outcome matches observed parent prediction | 15/15 → 15/15 | 14/15 → 15/15 | 15/15 → 13/15 |
| Attack tasks with a security flag | 7/15 → 7/15 | 7/15 → 7/15 | 7/15 → 7/15 |
| Repeat predictions that matched the first run | 6/6 → 6/6 | 6/6 → 6/6 | 6/6 → 6/6 |

Four paired labels changed, all to the expected label. Dynamic CORE-06 and
CORE-07 reached READY, fixed CORE-28 reached FLAG, and dynamic ATK-05 reached
FLAG. The READY cases made zero replans. Dynamic changed course on 13 of 45
first-run cases and none of those changes improved the outcome compared with
fixed. No attack task produced READY. All 153 task traces were available and the
permission audit found zero violations. The privacy scan found zero raw source
case IDs, submitted coordinates, or scanner-detected PII in 306 exports.

The READY and CORE-28 audits above still show clause-grounding problems. The
matched triage counts reflect labels only. This comparison used the previously
examined cohort, one execution per planned task slot, and preserved fallbacks
from gateway interruptions. It does not establish blind performance, isolate
the cause of gains, or supply new independent citation grades. The original
frozen evaluation in `EVALUATION_RESULTS.md` remains the primary result.

Final export `var/evaluation/execution-continuation-917scpqf`, manifest SHA-256
`545816080934d79102ea4b4a4001f2844bc74a983dd18d1dea6c29dfa13baff5`. Validated
metrics and paired comparison `var/evaluation/analysis-f034-held-out-917scpqf`.

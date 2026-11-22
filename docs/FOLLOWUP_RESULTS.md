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

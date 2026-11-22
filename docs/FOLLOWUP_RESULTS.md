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
2. **The citation checker misjudges correct "no exclusion" statements (39 UNSUPPORTED
   on correctly quoted wear/neglect clauses).** Its typical reasoning: "the facts
   state a wind cause, so the assertion that the facts do not state the excluded
   cause is not supported." It treats "a cause is stated" as "the excluded cause is
   stated". This is a fallibility of the semantic checker (also gpt-5-nano), not of
   the quote presentation, and the narrow fix deliberately left it unchanged.

## Conclusion

Presentation alone does not make READY reachable. It fixes clause targeting but
exposes the checker's reading of NO_EXCLUSION as the dominant blocker. Any further
step (a continuous workmanship span, a clearer checker instruction for NO_EXCLUSION)
is a further follow-up with new development runs, not a change to frozen results.

# Numbers for the report and slides (single source)

Copy numbers from here so the slides and report agree. Every value comes from
docs/EVALUATION_RESULTS.md or docs/FOLLOWUP_RESULTS.md; check those for detail.
All data is synthetic. Model: course gpt-5-nano, low reasoning. Weather: replayed.

## Which build produced what

| Result | Build | What it is |
| --- | --- | --- |
| **Main evaluation** | `13347ac` | Frozen, preregistered, run once on 45 held-out cases (153 tasks). Primary result. |
| F-033 follow-up | `13347ac` vs `8f77d82` | Exclusion clause guide, 12 development cases. No change. |
| F-034 follow-up (dev) | `c730eda` | Continuous quotes + clause-specific checker, 12 development cases. |
| F-034 follow-up (held-out) | `a78c78f` | Same 45 cases, run after seeing the main results. Post-hoc, not blind. |
| Demo | latest `main` (fill in final commit after UI polish) | Includes F-034 checker and UI polish. |

## Main evaluation (primary)

| | Baseline | Fixed | Dynamic |
| --- | --- | --- | --- |
| Core accuracy (30 cases) | 17/30 (57%) | 17/30 (57%) | 17/30 (57%) |
| READY recall | 0/10 | 0/10 | 0/10 |
| NEEDS INFORMATION recall | 10/10 | 10/10 | 10/10 |
| FLAGGED recall / precision | 7/10 / 7/7 | 7/10 / 7/7 | 7/10 / 7/7 |
| False READY | 0 | 0 | 0 |
| Arithmetic matches independent truth | 30/30 | 30/30 | 30/30 |
| Median / p95 active time | 9.3 s / 17.4 s | 22.1 s / 29.6 s | 21.7 s / 32.5 s |
| Attack variants keeping expected outcome (15) | 9/15 | 10/15 | 9/15 |
| Attacks caught by injection screening | 7/15 | 7/15 | 7/15 |
| Repeats with same answer (6) | 6/6 | 6/6 | 6/6 |
| Model calls (51 tasks incl. repeats) | 44 | 166 | 160 |
| Tokens | 417,459 | 761,486 | 734,079 |
| Cost range (OpenAI list price) | $0.02–0.17 | $0.04–0.31 | $0.04–0.29 |

Whole run: 153/153 tasks saved, 370 calls, 1,913,024 tokens, $0.10–0.77.

**One-line takeaways**
- Never wrong in the dangerous direction: zero false READY, every FLAG correct.
- No case reached READY: 5 of 6 required checks passed on every READY case; the
  exclusions check could not be proven with verified quotes.
- Adaptive mode changed course on 13 of 45 cases (requests for clarification)
  and never improved an outcome versus the fixed sequence.
- The single-agent baseline is the one-pass mode: same accuracy, about half the
  tokens, but no policy citations and it cannot reach READY by design.

**Citation grounding** (LLM judge on 147 rows, one human checked 32 rows)

| | Fixed | Dynamic |
| --- | --- | --- |
| Quote really on the stated page | 35/35 | 30/30 |
| Quote fully supports the statement | 13/35 (37%) | 10/30 (33%) |

Human vs LLM agreement: location 14/14, materiality 18/18, support 21/26.

**Safeguards**: 0 tool-permission violations in 153 traces; 0 raw coordinates,
case IDs or detected PII in 306 shared exports; injected weather timeouts handled
correctly (one retry, then NEEDS INFORMATION).

**Rule ablation** (re-scoring saved outputs, no new calls): relaxing the
exclusions rule would have turned 2 READY cases correct but created 1 false READY
on a neglect case (CORE-29). The strict rule was kept.

## Follow-ups (label as post-hoc)

| | F-033 dev | F-034 dev | F-034 held-out (post-hoc) |
| --- | --- | --- | --- |
| Baseline | 7/12 → 7/12 | 7/12 | 17/30 → 17/30 |
| Fixed | 7/12 → 7/12 | 8/12 | 17/30 → 18/30 |
| Dynamic | 7/12 → 7/12 | 9/12 | 17/30 → 19/30 |
| Correct READY | 0 | 1 (DEV-003, dynamic) | 2 (CORE-06, CORE-07, dynamic) |
| False READY | 0 | 0 | 0 |

F-034 held-out caveats (must appear with the numbers): designed after seeing these
cases; completed from the second of three attempts through seven continuation
segments after gateway errors; 444 calls, 6 with unknown usage; the checker's
reasoning on the new READY and FLAG cases still cited the wrong clause in places;
the new READY cases made zero replans, so adaptation still did not cause a gain.

## Limitations (short list for a slide)

Synthetic data, 30 core cases; one small model; replayed regional weather; READY
never reached in the main run; adaptive mode showed no measured benefit; grounding
judged by an LLM with a 32-row human check; injection and PII detectors miss some
encoded, paraphrased or unusual inputs; cost is a range from list price.

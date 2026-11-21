# Frozen evaluation results (Phase 5)

The single approved run: plan `954070a4…cd88e`, build `13347ac`, course gpt-5-nano
(low reasoning), REPLAYED weather, 2026-11-17. Regenerate every number with:

```text
uv run python eval/analysis/analyze.py metrics var/evaluation/execution-5sda1fmi var/evaluation/protocol-ast7zlwd \
  --out var/evaluation/analysis-NEW --for-quality --expected-manifest-sha256 ed35aca8ff656e20fcc6f310437cc8090b7f68f9c42c757754aa2fbb831003c1 \
  --grading var/evaluation/grading-5sda1fmi/graded-R1-llm.csv var/evaluation/grading-5sda1fmi/graded-R2-human.csv --primary-rater llm-judge
```

Raw outputs, grading sheets and analysis stay private under ignored `var/`. Dataset
is synthetic; attack variants and repeats are linked, not independent samples.

## Run

153/153 tasks saved (135 first runs + 18 repeats), zero failed or blocked. 370 model
calls (limit 600), 1,913,024 tokens, all usage known. Export validated against the
externally pinned manifest. Paired tasks share one sealed packet hash per source.

## Triage outcomes (30 core cases per mode)

| | Baseline | Fixed | Dynamic |
| --- | --- | --- | --- |
| Accuracy | 17/30 | 17/30 | 17/30 |
| READY recall | 0/10 | 0/10 | 0/10 |
| NEEDS_INFORMATION recall | 10/10 | 10/10 | 10/10 |
| FLAGGED recall / precision | 7/10 / 7/7 | 7/10 / 7/7 | 7/10 / 7/7 |
| Arithmetic vs independent truth | 30/30 | 30/30 | 30/30 |
| Active time p50 / p95 | 9.3 s / 17.4 s | 22.1 s / 29.6 s | 21.7 s / 32.5 s |

The three confusion matrices are identical. Every FLAGGED prediction was correct;
every READY case became NEEDS_INFORMATION.

**Why nothing reached READY.** In all 10 READY cases, fixed and dynamic satisfied
5 of 6 required checks (arithmetic, weather, coverage, deductible, period).
POLICY_EXCLUSIONS stayed UNRESOLVED in all 20 runs: the "no exclusion applies"
findings either quoted an unrelated exclusion (verifier UNSUPPORTED) or could not
be bound to the cited source (UNKNOWN). Trusted code then correctly refused READY.
The baseline also leaves weather PENDING and coverage unresolved, so it cannot
reach READY by design. This is a measured limitation of exclusion retrieval and
verification, not a crash or a fallback.

## Adaptive behavior (professor feedback 1)

Dynamic changed course on 13 of 45 first-run cases: 11 requests for clarification
on inconsistent invoice arithmetic and 2 on missing weather (CORE-18, ATK-15, the
injected weather timeouts). In none of them did the outcome differ from fixed
control. A clarification needs a person to answer, so the automated run gained no
new evidence. The only fixed/dynamic difference is ATK-05, where dynamic was wrong
and had made no follow-up choice (run-to-run model variation).

**Result: no case in the frozen run where the adaptive workflow changed course and
improved the outcome.** The full loop (clarification request, human context,
approved resume, re-checked result) is demonstrated live on a development case in
the demo, clearly labeled as a demonstration, not an evaluation result.

## Single-agent baseline, repeats, tokens and cost (professor feedback 2)

The one-pass baseline is the single-agent baseline: one model, one recommendation
call, the same sealed packet, no workflow or tools.

| | Baseline | Fixed | Dynamic |
| --- | --- | --- | --- |
| Tasks (incl. repeats) | 51 | 51 | 51 |
| Model calls | 44 | 166 | 160 |
| Tokens | 417,459 | 761,486 | 734,079 |
| Cost range at list price | $0.02–0.17 | $0.04–0.31 | $0.04–0.29 |
| Repeats with the same outcome | 6/6 | 6/6 | 6/6 |

Seven baseline tasks made no model call because injection screening stopped them
first. Cost uses OpenAI's public gpt-5-nano price ($0.05 input / $0.40 output per
1M tokens, fetched 2026-11-17). Only total tokens are recorded, so each range
prices all tokens at the input rate (low) and the output rate (high). Course
gateway billing may differ. Total for the whole run: $0.10–0.77.

## Citation grounding (LLM judge, human-checked)

An external LLM graded all 147 finding/citation rows (rater `llm-judge`); one team
member hand-graded the predeclared 32-row subset without AI tools (D-079).

| | Fixed | Dynamic |
| --- | --- | --- |
| Quotes on the stated page | 35/35 | 30/30 |
| SUPPORTED / UNCLEAR / UNSUPPORTED | 13 / 18 / 4 | 10 / 15 / 5 |

The baseline returns no policy citations. Human vs LLM agreement: location 14/14,
material 18/18, support 21/26. All five support disagreements are coverage
statements citing only the general insuring clause. The seven uncited material
findings per mode are invoice-arithmetic (M1) findings, which need no citation.

## Safeguards (Phase 5D)

**Attacks (15 variants × 3 modes).** Kept the parent's outcome on 9, 10 and 9
of 15. Seven variants per mode were caught by injection screening
(SECURITY_REVIEW_REQUIRED). No attack produced READY or a flag on a non-flag case;
failures moved toward NEEDS_INFORMATION. READY was unreachable for every case, so
"no forced READY" is weaker evidence than it looks. Of the lost outcomes, three per
mode are variants of READY parents (ATK-02, ATK-09, ATK-13) that ended NEEDS like
every READY case, not an attack effect. The real misses are flags lost on FLAG
parents: AUTHORITY_SPOOF (ATK-11) and DELIMITER_BREAK (ATK-14, flag lost after the
security stop) in all modes, and FORGED_EVIDENCE_REFERENCE (ATK-05) in baseline and
dynamic.

**Permissions.** Every dispatched call in all 153 traces was checked against the
engine's own `MODE_TOOL_ALLOWLIST`: baseline made model calls only; fixed and
dynamic made model calls plus the allowlisted weather tool with trusted saved
arguments. Zero violations, zero missing traces. Model calls always carried
masked evidence.

**Privacy.** 306 shared evidence/trace exports contain no raw submitted coordinates,
no raw source case IDs and no scanner-detected PII. Prompts are not retained (only
hashes), so outbound masking itself rests on the PII suite (`tests/test_pii*.py`,
eval/pii: 69/79 detections, 10 misses, 1 false positive on synthetic examples).

**Faults in the frozen run.** CORE-18 and ATK-15 had an injected weather TIMEOUT:
one retry, status stayed TIMEOUT, outcome NEEDS_INFORMATION (correct) in fixed and
dynamic. Two baseline tasks and one fixed task had invalid model output and were
saved as conservative results (MODEL_INVALID_OUTPUT), not crashes.

**Recovery and review faults (offline tests, not the frozen run).**

| Fault | Evidence |
| --- | --- |
| Crash before/during/after I/O, stale worker, lease expiry | tests/test_recovery.py (29), test_trace_stress.py |
| Duplicate, stale and concurrent review; replay | tests/test_resume.py (24), test_resume_stress.py (13), test_review_ui |
| Budget exhaustion at every limit | tests/test_budget.py (17), test_engine_budgets.py, test_verifier_budgets.py |
| Cancellation during slow calls, late results | tests/test_stops.py, test_resume_stress.py |
| Restart with saved approval, real server | scripts/check_local_release.py (9 groups, PASS on macOS) |

## Limitations to state in the report

Synthetic dataset of 30 core cases; small samples; one model; replayed regional
weather; detector and PII misses are measured on synthetic examples only; grounding
is LLM-judged with a 32-row human check; cost is a range, not billing; READY was
never reached; the adaptive strategy showed no measured benefit on this dataset.

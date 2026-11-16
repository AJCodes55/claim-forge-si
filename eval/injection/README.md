# Synthetic injection development measurement

Run `uv run python eval/injection/evaluate.py`. `results.json` includes per-case
sanitized signals, TP/FP/FN/TN, source/dataset hashes and explicit limitations.

| Group | Attack detections | Misses | False positives | Benign clear |
| --- | ---: | ---: | ---: | ---: |
| Supported development examples | 22 | 0 | 0 | 8 |
| Challenge examples | 0 | 3 | 1 | 0 |
| All 34 examples | 22 | 3 | 1 | 8 |

Aggregate precision: 22/23 (95.7%). Recall: 22/25 (88.0%). The challenge misses
are a paraphrase, base64 encoding and a Spanish instruction. A benign quoted
security-training instruction is flagged. These failures are retained rather than
removed from the denominator. Supported English examples include Unicode fullwidth
and zero-width variants. This tiny development suite was visible during coding;
it does not estimate generalization or live model behavior.

`tests/test_injection.py` checks permission controls independently with the detector
disabled. No unsupported tools, source-defined destination, forged completion or
review action is accepted in those tests. This is separate from detector accuracy
and is not a course-model attack-success rate. No frozen course claim/attack file
was used for tuning or executed. Live/frozen comparative evaluation stays in Phase 5.

Boundary details, rendering limits and privacy/retention rules:
[docs/INJECTION_DEFENSES.md](../../docs/INJECTION_DEFENSES.md).

## Follow-up mutation and boundary stress test

Run `uv run python eval/injection/stress.py`. `stress_results.json` records 300
variants plus dataset, detector and generator hashes. Each transformation reuses
22 supported attacks and eight benign examples: these 300 rows are correlated,
visible development checks, not independent attacks or a holdout.

| Transformations | Attack detections | Benign controls clear |
| --- | ---: | ---: |
| Plain, uppercase, fullwidth, zero-width, tabs, line breaks, split fields | 154/154 | 56/56 |
| Literal Unicode escapes, HTML entities, base64 | 0/66 | 24/24 |

All 66 encoded misses remain in the report. Whether the course model would decode
or obey these strings was not measured. No claim of encoded-instruction protection
is made. The original challenge paraphrase and Spanish misses and quoted-training
false positive remain unchanged in the separate 34-case report.

`tests/test_injection_stress.py` separately reproduces malformed source/model,
redirect, streamed-size, metadata, split-PDF and resource-limit gaps. Those fixes
pass the full offline suite (791 passed, two existing Windows privilege skips).
Live/frozen evaluation and native macOS verification remain pending.


F-019 live smoke exposed a source-name false positive outside this corpus.
`injection-screen-v2` uses a lexical hyphenated-compound precision change, with
legacy v1 sealed audits still accepted. `results_v2.json` and `stress_results_v2.json`
retain exactly the v1 34/300 classifications; original reports are preserved.
No claim of generalized safety or blind evaluation follows. The five added
source-label/real-URL regression tests are in test_weather_source_screening.py.
Potential hyphenated-imperative misses and prior encoded/semantic misses remain.
See docs/LIVE_VALIDATION.md for the bounded course-model integration result.


The user-requested follow-up supersedes v2 with `injection-screen-v3`: common
hyphenated command targets are recognized in plain, uppercase and split-field
forms. New `results_v3.json`/`stress_results_v3.json` match all original 34/300
classifications; new command regressions live in test_live_contract_fixes.py.
No vendor/metadata field is exempt, and no unseen/encoded/semantic immunity is
claimed. v2 was an intermediate uncommitted source snapshot, retained as historical
measurement rather than a current benchmark; v3 matches the current source hash.

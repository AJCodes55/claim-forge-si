# Basic PII evaluation and closeout

Version: pii-synthetic-v1 | 2026-11-15 | Local changes only

## Protocol and interpretation

94 manually labeled synthetic cases: 41 development, 41 predeclared holdout and 12 challenge cases. Labels and the holdout were sealed before detector changes. Development misses guided fixes; holdout was first evaluated after those fixes. Challenge failures remain included. This is a small template-based set authored by the same coding agent, not an independent blinded audit or real-world privacy certification.

The conventional holdout varies values within development-like formats; it tests those formats, not unseen syntax or population generalization. The challenge set deliberately tests previously unsupported forms and an ambiguous non-person phrase. Synthetic-only use remains mandatory.

## Results

| Set | Cases | PII entities | Exact matches | Missed entities | Extra entities | Precision | Recall | Clean controls unchanged |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| development before fixes | 41 | 34 | 28 | 6 | 3 | 90.3% | 82.4% | 10/10 |
| development | 41 | 34 | 34 | 0 | 0 | 100.0% | 100.0% | 10/10 |
| holdout | 41 | 34 | 34 | 0 | 0 | 100.0% | 100.0% | 10/10 |
| challenge | 12 | 11 | 1 | 10 | 1 | 50.0% | 9.1% | 0/1 |
| All current cases | 94 | 79 | 69 | 10 | 1 | 98.6% | 87.3% | 20/21 |

Exact matching requires the same class and character boundaries as the manual label. The evaluator also records character coverage and extra-redacted characters, so boundary errors are not hidden or confused with full leaks. Null ratios mean no applicable denominator. Failed/missed cases are never dropped.

## Current per-class results across all 94 cases

| Class | Expected | TP | FN | FP | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| CLAIM_ID | 6 | 6 | 0 | 0 | 100.0% | 100.0% |
| EMAIL | 9 | 8 | 1 | 0 | 100.0% | 88.9% |
| LOCATION | 9 | 8 | 1 | 0 | 100.0% | 88.9% |
| PERSON | 23 | 19 | 4 | 1 | 95.0% | 82.6% |
| PHONE | 13 | 12 | 1 | 0 | 100.0% | 92.3% |
| POLICY_ID | 9 | 8 | 1 | 0 | 100.0% | 88.9% |
| STREET_ADDRESS | 10 | 8 | 2 | 0 | 100.0% | 80.0% |

## Fixes completed from development evidence

- Names in explicit Name fields now support lowercase spelling; full names may include middle initials.
- Common phone extensions are included in the masked span.
- Explicit policy/account-number fields work without requiring a colon.
- Labeled integer coordinates are masked in place but short numbers are not learned globally, preserving ordinary quantities.
- Sentence-ending periods stay outside address spans.
- Rules use pii-context-v2 and evidence-view-v3-evaluated-pii. Previous v1/v2 records remain privately parseable but require fresh preparation before current dispatch/export.

## Remaining failures and privacy boundary

Challenge set: 10 of 11 entities missed and one non-person phrase over-redacted. Failures include previously unseen bare names, name mentions without the supported cues, obfuscated email/phone formats, nonstandard addresses, split policy identifiers and degree-format coordinates. The literal phrase Contact: Roof Repair Desk is mistaken for a person. One initial-and-surname example is detected. These failures are not waived as successful detections.

Do not use this feature to send real claimant data to a model. A heuristic second scan shares the same recall limitations. Explicit confirmed/configured identities remain useful for additional masking, but neither that mechanism nor test success guarantees all identifiers were found. Stronger NER/manual review may be needed if the project later broadens beyond synthetic data.

## Completion gate

The agreed basic synthetic-data feature is closed when supported-format cases have no missed entities or extra redactions, clean controls preserve financial/date/policy text, all request/export fail-closed and source-span tests pass, the full local suite has no failures, and challenge limitations are recorded. This is a scope-limited course-prototype gate, not permission for real-data use. Mac verification may happen later before team handoff.

## Reproduce

```bash
uv run python eval/pii/evaluate.py --split development --output var/pii-verification/development.json
uv run python eval/pii/evaluate.py --split holdout --output var/pii-verification/holdout.json
uv run python eval/pii/evaluate.py --split challenge --output var/pii-verification/challenge.json
uv run pytest -q
```

The saved before-fix report records the earlier implementation hash; rerunning today intentionally produces current results. No cloud/model/API calls are made. The separate frozen insurance-claim benchmark was not used for tuning or changed. Nothing is staged, committed or pushed.

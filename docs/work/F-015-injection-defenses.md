# F-015: Prompt-injection boundaries and permission tests

Status: MERGED in PR #6 (`8f0b5d7`); prior local/push notes below are historical
Started: 2026-11-15 · Rollback point: `d363258` (merged PR #5)
Branch: `feature/phase3-injection-defenses`
Plan reference: PLAN 3C–3E; SRS SEC02–SEC04

## Scope

Screen narratives, invoice fields, extracted PDF pages, retrieved policy text,
tool output and verifier assertions. Save versioned signals without source text;
stop affected model submission and preserve the human review gate. Keep security
status separate from approved insurance inconsistency rules. Enforce finite tools,
strict model reply contracts, trusted arguments and fixed destinations even if the
detector misses. Use separate synthetic security examples, never frozen attacks.

No new dependencies, live model calls, frozen-dataset changes, commits or pushes.
Recovery, executed review/resume and complete tracing remain separate chunks.

## Steps

- [x] Fetch GitHub and verify main; PR #5 merged at `d363258`; no unmerged branches.
- [x] Baseline Windows offline suite: 682 passed, two privilege skips (42.97s).
- [x] Add bounded, fail-closed screening and escaped JSON evidence framing.
- [x] Integrate model/tool boundaries and preserve full-page PDF screening audit.
- [x] Exercise detector, PDF rendering tricks, verifier, persisted review/export,
  strict output and permission controls with detection forcibly disabled.
- [x] Record detection misses/false positives separately from permission results.
- [x] Review diff, update context and run full offline suite.

## Notes

Git continues showing historical frozen-file status flags although the content
diff is empty; preserve all frozen bytes. Local `.env` remains untouched. Bounded
pattern detection cannot establish semantic immunity; false positives require
manual handling. Prompt framing versions change; live dev quality remains to be
rechecked before claiming unchanged course-model quality.


## Verification

- Initial baseline: 682 passed, two existing Windows privilege skips (42.97s).
- Initial regression found two old tests expecting model/weather dispatch for a
  now-quarantined document; updated expectations to assert the stronger boundary.
- A scanner-failure test initially patched global Unicode normalization and affected
  pytest rendering; confined the patch scope, then reran successfully.
- Full regression exposed a correction-path assertion: retained allowlisted contract
  paths while replacing hostile unknown keys, rather than losing useful diagnostics.
- Dedicated security file: 70 passed (1.07s), including poisoned dynamic policy.
- Final full suite: `python -m pytest -q`: **754 passed, two skipped in 39.11s**.
- Separate detector measurement: 22 TP / three FN / one FP / eight TN on 34 visible
  synthetic development examples (95.7% precision, 88.0% recall). Hashes verified.
- All 21 frozen files match original FREEZE hashes; actual data/ diff is empty.
- Whitespace review uses Git cr-at-eol for existing CRLF files; no whitespace errors.
- No live endpoints or model success-rate evaluation; no native macOS test yet.
- No dependencies, schema-breaking replacement, DB migration, staging, commit/push,
  .env edits, or frozen workflow execution. Two additive contract fixtures added.

## Pick-up notes

The user approved the verified checkpoint commit/push on 2026-11-15; publish it
and leave PR creation/merge to the user. Prior local-only notes are historical. Do not start another branch
as though these changes were merged. D-053 and docs/INJECTION_DEFENSES.md describe
operational behavior and limitations; live dev model-quality validation remains
pending before any quality claim. Recovery/resume/tracing are subsequent chunks.

## Follow-up stress review (user requested 2026-11-15)

The initial local closeout above was followed by an adversarial boundary review.
No work was committed/staged and no dependencies or frozen evidence were changed.

- Initial `tests/test_injection_stress.py` run: **21 failures** across malformed
  model replies, redirect-following HTTP clients, cross-field instructions,
  malformed weather values/arrays/units and raw source-error disclosure.
- Fixed the demonstrated boundaries: bounded streamed model parsing and content,
  sanitized metadata, direct-client content validation, explicit no-redirect
  model/weather calls, finite aligned typed weather/cache validation, generic
  source errors, aggregate ordered source/page screening and normalized limits.
- Added PDF page splitting, streamed size limits, metadata injection, corrupt cache,
  extreme integers/NaN/infinity/booleans, node/aggregate limits and redirect probes.
- 300 deterministic visible development mutations: **154/220 attack variants
  detected, 66 encoded misses, 80/80 benign variants clear**. These are correlated
  variants, not independent estimates, frozen benchmarks or live model success.
  Base64/HTML entities/literal Unicode escapes remain intentionally unclaimed.
- Original 34-case measurement unchanged: three misses and one false positive.
- Final full regression: **791 passed, two existing Windows privilege skips in
  50.10s**. This supersedes the earlier 754-test checkpoint.
- Decision D-054; machine reports are eval/injection/results.json and
  eval/injection/stress_results.json; generator is eval/injection/stress.py.
- No live source/model requests. Remaining live-model influence and native macOS
  checks are documented limits; no known failing offline regression remains.


## Publication authorization

User requested "time to push it then" after the 791-test stress checkpoint. This
authorizes this feature commit/push only. Related planning, handover and evaluation
artifacts are included; environment/private runtime/frozen data files are excluded.

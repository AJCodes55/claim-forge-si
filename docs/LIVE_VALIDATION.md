# Controlled live course-model smoke check (2026-11-15)

## Scope and result

User configured their own ignored .env. Verified key presence, live profile,
course Portkey endpoint, course gpt-5-nano route and reasoning_effort=low without
printing configuration/key values. One minimal live probe returned the expected
JSON: 33 reported tokens, 6457 ms observed. Authentication and the course route
worked; credentials are neither in this document nor Git.

One synthetic structured roof-wind claim then exercised FIXED_SEQUENCE_CONTROL,
source-bound policy retrieval, declarations/arithmetic, REPLAYED weather, actual
recommendation/semantic model calls, saved human more-evidence approval, SQLite
close/reopen, child resume, idempotent replay, synthetic final acceptance and native
sanitized trace export. This is a small integration observation, not Phase 5
comparison/evaluation, live weather validation or a triage-accuracy guarantee.
No core/attack claim workflow or frozen dataset tuning was performed.

## Issue discovered and corrected

The first two isolated setup attempts reached saved security review with zero
claim-model calls: source metadata "Open-Meteo Historical Weather API" followed by
a public endpoint URL was misread as the verb "open" plus URL across fields.
The private diagnostic script also initially referenced checks on the result
instead of CaseState; that script mistake was corrected without changing contracts.

Regression reproduced the vendor-label false positive before the source fix.
Detector v2 treats a hyphenated compound as distinct from an imperative URL verb,
while preserving real standalone/split-field URL instructions and open-https://
forms. Metadata remains scanned; nothing is bypassed or whitelisted by source.
Legacy sealed v1 signals remain accepted and readable. Existing finite detection
limitations remain; hyphenated imperative compounds can be missed by this lexical
rule. Permission enforcement, fixed endpoints and human gate stay independent.

The same 34 visible synthetic detector examples retain 22 TP, 3 FN, 1 FP and 8 TN
(precision 95.7%, recall 88%). All 300 correlated stress variants retain their prior
classifications, including the 66 encoded misses. These are visible development
measurements, not blind validation or live model attack-success evidence.
New v2 evidence is separate in eval/injection/results_v2.json and
stress_results_v2.json; original v1 artifacts and dataset labels are preserved.

## Successful live workflow observation

| Measurement | Original run | Human-authorized child (cumulative) |
| --- | ---: | ---: |
| Outcome | NEEDS_INFORMATION | NEEDS_INFORMATION |
| Stop | CHECKS_COMPLETED | CHECKS_COMPLETED |
| Model requests | 2 | 6 |
| Reported total tokens | 11930 | 29168 |
| Active checkpoint time, ms | 13045 | 37483 |
| Tool attempts | 3 | 3 |
| Replans | 0 | 1 |
| Retained validated findings | 0 | 2 |
| Validation-error count | 4 | 5 |

The child added four actual model calls and 17238 reported tokens, with no extra
source call. Original limits remained 36000 declared token allowance, 120 active
seconds, eight tool attempts and two replans. Output allowances reserved over the
lifetime total 48000; this is cumulative reservations across calls, not tokens
spent or simultaneous pending reservations. Endpoints also charge input tokens,
so output caps do not prove a hard total-token ceiling. Actual reported usage was
29168 for the claim, or 29201 including the separate 33-token connection probe.
Pricing provenance/cost and course quota limits remain unknown.

Original coverage/exclusions were unresolved. Child coverage became SATISFIED;
exclusions remained UNRESOLVED, so trusted code correctly retained NEEDS_INFORMATION.
No claim of improved accuracy follows from this one synthetic observation. Final
ACCEPT_RECOMMENDATION completed a simulated review of that recommendation, not
insurance approval/payment or proof that all required evidence was present.

Verified assertions:

- Original packet/result stayed immutable and child used original cumulative limits.
- Saved approval resumed after closing/reopening the database; this live check did
  not kill the OS process. Real crash/restart probes remain offline evidence.
- Resume and historical-review replays made no extra calls; saved weather stayed.
- Known synthetic identity canaries were absent at every actual outbound boundary;
  the guard would abort before dispatch on a raw match. This is finite canary
  evidence, not comprehensive arbitrary-PII recall.
- Root/child native trace exports validated with 25/31 events. Child marked five
  inherited calls and four local model calls; raw canaries were absent in exports.
- Synthetic final review reached COMPLETED. No real claim or real PII was used.

The successful private run is under ignored var/live_validation/e2e-089494fbc4/.
Raw SQLite/canonical artifacts stay private; sanitized event exports and safe
numeric report are available there. The probe and two blocked setup attempts are
also retained locally. Do not commit runtime files or the local key.

## Verification and remaining work

Five new weather-label/URL regression scenarios passed with the existing injection
and boundary tests (112 focused checks). Final offline regression: 993 passed,
two existing Windows file-symlink privilege skips, no warnings in 101.59s.
All 21 frozen evidence hashes remain unchanged; dependencies/lockfile unchanged.

This verifies the course-model connection and one fixed-control review/resume path.
It does not validate all three modes, adversarial live-model behavior, native Mac,
live weather or the frozen benchmark. Exclusion/citation quality still needs honest
comparative evaluation and may need dev-only improvement. Review this small detector
fix/checkpoint before Monisha UI/evaluation handoff. No commits or pushes yet.


## User-requested follow-up fixes and live recheck

The user requested fixes for the detector tradeoff and output-contract failures.
Current versions are injection-screen-v3, baseline-v10-exact-evidence-ids and
policy-support-v9-strict-conditions. Earlier v2 measurements above describe the
intermediate uncommitted detector; v3 artifacts are the current measurements.

- Detector v3 recognizes common hyphenated command targets (browser, URL, file,
  request, data and related nouns), in ordinary, uppercase and split-field forms.
  Vendor metadata remains clear without exempting a brand or metadata field.
  Unknown compounds/encodings/paraphrases remain finite-detection limits.
- Recommendation prompts expose an explicit exact-ID catalog. A misspelled ID can
  recover only when each unknown declared reference is explicitly cited and its
  exact quote maps uniquely to a policy source in this same run. No prefix/fuzzy
  repair, foreign source lookup, ambiguous quote acceptance or unexplained ID drop.
  All repaired citations still need normal location and semantic verification.
- New strict verifier protocol requires an explicit missing_conditions array of
  substantive facts or []. Placeholder strings are rejected, never converted into
  SUPPORTED. A managed assessment may make one format-correction request only
  with known usage and remaining original token/time allowance. The rejected reply
  is not echoed. Both calls and combined usage are audited; real missing facts or
  exhausted/unknown allowance keep UNKNOWN. Standalone/legacy judgments are readable;
  the initial baseline still has no semantic checker or extra correction call.
- Current v9 supported audits allow one call or exactly two for this bounded
  correction; legacy supported audits still require one. Trace schemas preserve
  prior prompt versions and admit the new versions. Previous binaries may reject
  new protocol metadata; restore a matching DB backup for code rollback.

Full offline verification: **1034 passed, two Windows file-symlink privilege skips,
no warnings in 90.35s**. The focused follow-up/source/verifier/trace/budget set had
113 passing checks. New strict protocol fixtures preserve legacy reads. Tests cover
sentinels, real conditions, repeated invalid replies, unknown/exhausted usage,
combined local allowance, exact/ambiguous/foreign/uncited source references and
21 hyphenated-command variants. The same 34/300 detector corpora retain all prior
classifications; v3 reports preserve the known three false negatives/one false
positive and 66 encoded stress misses. No frozen cases or dependencies changed.

One additional actual course gpt-5-nano fixed-control run used four calls and
16910 reported tokens, 41172 ms active counters, three tools and zero replans,
within unchanged limits. Raw canary checks and native trace export passed (35
events). The new prompt produced valid strict verifier judgments with no placeholder
correction needed live; the fallback is verified offline, not claimed as triggered
by this live sample. Two exact citation rebindings succeeded. One unexplained
reference and one unbound/ambiguous quotation were still rejected. Coverage became
SATISFIED; two proposed EXCLUSION assertions were UNSUPPORTED and removed, leaving
exclusion completion unresolved and outcome NEEDS_INFORMATION. Model category and
quote errors therefore remain quality limitations; nothing was forced to READY.

Private recheck artifacts: var/live_validation/e2e-88715f4662/. Original live parent/
child results remain immutable. This recheck was a new synthetic original run,
not a second paid review/resume cycle. Total reported consumption across the
connection probe, original six-call cycle and four-call recheck was 46111 tokens
across eleven calls. Billing/pricing remains unknown. No further live calls,
commits or pushes are needed without a separately agreed next checkpoint.

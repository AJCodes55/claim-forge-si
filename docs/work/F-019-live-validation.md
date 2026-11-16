# F-019: Controlled live course-model validation

Status: DONE; follow-up fixes/live recheck verified, checkpoint commit/push explicitly authorized
Branch: feature/phase3-live-validation · Base/rollback: 8209546 (PR #9 merged)

User saved their own key locally and asked to continue. Validate configuration
without printing .env/key values. One minimal course-managed gpt-5-nano request
first; if authenticated, a small synthetic review/resume check with replayed
weather and an isolated ignored database. Never run frozen core/attack workflows,
never tune on them, and never substitute another model or endpoint. Preserve
per-run global budgets and stop on auth/quota/uncertain usage failures. This is
bounded integration validation, not a statistical quality/cost/security benchmark.
Private raw runtime artifacts stay ignored; share only sanitized results/traces.
No commits/pushes or policy/settings/dependency changes are authorized here.


Initial live gateway probe succeeded (33 tokens). Two isolated synthetic prep
attempts made zero claim-model calls: the detector falsely joined the vendor
label Open-Meteo and public endpoint into an imperative URL instruction. A private
reporting-script attribute mistake was also corrected. Do not bypass screening;
regression first reproduced the false positive, then apply a versioned lexical
fix for hyphenated source names while preserving standalone/split URL instructions.
Legacy sealed v1 signals remain readable; new outputs use injection-screen-v2.
No frozen cases/data or detector development labels are changed. Additional
offline security/regression checks must pass before live smoke is retried.


## Verification and outcome

Gateway/key/course route probe succeeded: 33 reported tokens. One corrected live
synthetic fixed-control claim completed saved review, DB reopen/resume, replay and
synthetic acceptance, with native root/child trace export and raw-canary guards.
Six actual workflow model calls, 29168 reported tokens and 37483 ms active counter
inside original limits; child made no repeated source call. Outcome remained
NEEDS_INFORMATION because exclusions remained unresolved. Cost/pricing unknown;
one sample cannot prove quality, latency, arbitrary PII recall or attack success.

Detector v2 precision regression plus original security tests: 112 passed. Full
offline suite: **993 passed, two existing file-symlink Windows skips, no warnings
in 101.59s**. Detector 34-case/300-variant development classifications unchanged;
retain known misses/false positive and v1 reports. Five new regression examples
preserve actual URL commands while permitting vendor source labels. See
docs/LIVE_VALIDATION.md for the full bounded observation and limitations.
No frozen workflow, dependency/lockfile change, real PII, commit or push.

## Pick-up

Branch feature/phase3-live-validation; no commit/push authorization. Review the
small v2 detector fix and measured live evidence, then checkpoint only if user
asks. Full three-mode/frozen evaluation and Monisha UI/demo integration remain
separate next work; unresolved semantic exclusions are a known quality limitation.


## Follow-up double-check (no extra API calls)

User asked what still deserves scrutiny. Read-only inspection of the saved live
parent/child audits identified concrete quality causes: the parent dropped three
findings for a fabricated/truncated evidence ID, and its location-valid coverage
assessment stayed UNKNOWN because the model returned a nonempty missing_conditions
list containing "None identified". Child processing recovered some exact quotes,
but one citation remained unbound and a separate exclusion assessment genuinely
requested causal clarification. The NEEDS_INFORMATION outcome is therefore not
solely missing claim documents; citation/output-contract behavior also contributes.
Do not count this smoke as triage-accuracy evidence. Any follow-up should keep
source verification conservative and improve model contract adherence explicitly.

Direct detector edge probes reconfirmed the documented v2 tradeoff: vendor metadata
is clear; standalone/split/direct-hyphen URL commands remain detected; the compound
"open-browser https://attack.invalid" is missed. Before approving a v2 checkpoint,
consider narrowing the compound exception with explicit adversarial/benign tests
rather than ignoring all hyphenated imperative words. Avoid a brand/source bypass.
No product code, live request, commit or push was made during this double-check.


User authorized fixing the follow-up concerns. Keep base/rollback 8209546. Add
regressions for hyphenated URL commands without a vendor bypass, exact unique
quote binding for misspelled IDs (never fuzzy/foreign/uncited references), and a
strict versioned verifier reply protocol rejecting placeholder conditions. At most
one format correction shares the same token/time budget; no implicit upgrade to
SUPPORTED and no extra correction in one-pass baseline. New prompt/detector
versions retain legacy trace/audit parsing. Offline tests before one bounded live
synthetic fixed-control recheck. No commit/push, dependencies or frozen-case tuning.


### Follow-up fix results

User-authorized changes completed: detector v3 catches the 21 plain/split/uppercase
hyphenated-URL command regressions; recommendation v10 supplies an exact-ID catalog
and repairs only explicitly cited unknown references through unique current-source
quotes. Invalid/ambiguous/foreign/uncited references remain rejected. Strict verifier
v9/V2 reply protocol rejects placeholder/omitted conditions, with at most one
budgeted format correction and full combined accounting. No rejected response is
echoed; actual conditions/unknown usage/exhaustion still yield UNKNOWN. Legacy
judgment reads, old prompt metadata and single-call supported audits stay valid.

Final offline run: **1034 passed, two existing Windows file-symlink skips, no
warnings in 90.35s**. Focused follow-up run: 113 passed. Same 34/300 detector
corpora classifications unchanged, including retained known misses. Two new strict
reply fixtures and the source/allowance/protocol boundary regressions are included.

One fresh live fixed-control recheck used four actual nano calls/16910 tokens and
41172 ms active time, with no settings/budget increase. It recovered two citation
bindings and satisfied coverage. The strict response format needed no live retry;
its bounded repair fallback is covered offline. One unexplained reference and a
quote remained rejected; two incorrect EXCLUSION claims were UNSUPPORTED, so the
case correctly remained NEEDS_INFORMATION with exclusions incomplete. This does
not prove generalized quality or a perfect-output model. See LIVE_VALIDATION.md.

All 21 original frozen evidence hashes match. No dependency change, frozen-case
workflow/tuning, stage, commit or push. Total observed reported tokens across
probe + original live cycle + recheck: 46111 in eleven requests; pricing unknown.
Ready for review before an explicitly authorized checkpoint; do not claim all-mode
quality, native macOS or live attack-success validation.


## Approved feature publication

User explicitly requested commit/push after assessing confidence. Publish the
verified F-019 feature branch checkpoint, including source/regressions, historical
v2/current v3 synthetic detector artifacts and safe Markdown results. The user
opens/merges PR; no automatic merge. Credentials, .env and raw runtime remain
ignored. No further API calls or benchmark claims are part of this publication.

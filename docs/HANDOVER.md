# Handover: read this first, every session

Last updated: 2026-11-16. F-019 is merged in PR #10 (33be004).
Base main matches GitHub; frozen evidence remains unchanged.

**Active branch:** feature/phase4-api-run-management (F-020 verified checkpoint; unmerged, no PR yet).
Base/rollback: 33be004. Work: docs/work/F-020-api-run-management.md.

## Current working agreement

User is taking Phase 4 API/UI/integration work sequentially; Monisha can take final
evaluation/results. Current chunk is API/run management only, no UI yet. User
explicitly authorized this checkpoint's commit/push after final review on
2026-11-16. Future chunks still need explicit commit/push approval. User approved
adding and locking FastAPI,
Uvicorn and python-multipart on 2026-11-16; dependency/lock edits are now local.

F-020 HTTP implementation is local: typed intake/confirmation and job responses,
background investigation/resume, status/results/checks/history, human review,
explicit recovery/cancellation and existing masked/trace exports. SQLite v4 saves
bounded job receipts; one worker/OS coordinator per DB, pinned nonsecret settings,
no automatic replay of uncertain claimed work. Server is loopback-only with
same-origin/body limits and sanitized errors. Startup: `adjudicator serve --offline`
(fake model/replayed weather), or live with the operator's local course settings.
Use a separate offline DB and read docs/API.md before opening an existing v3 DB.
Only isolated test databases were migrated; the user's working DB was not opened.

Final verification: **1069 passed, two existing Windows skips, one Starlette/httpx
compatibility deprecation warning in 117.74s**. Includes real Uvicorn HTTP smoke,
process-crash/expiry recovery, concurrent replay and transport cleanup. Lockfile,
whitespace and all 21 frozen hashes verified; data/ diff is empty despite existing
working-tree flags. Final pre-push review added two probes: HTTP recovery cannot
steal a live worker/override its lease clock, and failed queue insertion rolls back
acceptance without dispatch. All **37 API checks passed in 16.58s**, including the
real-server smoke. No application change was needed during that final review.
This checkpoint is approved for commit/push; the user handles PR creation/merge.
No live calls, frozen workflow runs or working-database changes.
Next after merge of this chunk: claim input/validation UI, then progress/
evidence UI, then review/resume UI, then integration/demo readiness. Do not start
all UI pieces at once. macOS verification and final evaluation remain later.

Before coding: fetch GitHub, compare to main and preserve all local work. Real
`.env` files/credentials stay private. Include relevant planning/docs in eventual
approved commits. The private repo does not authorize publishing policy material.

## Completed checkpoints

- Phase 1 foundation and Phase 2 engine are merged (PR #4). Detailed historical
  reasoning is in DECISIONS D-001–D-049 and work files F-001–F-013.
- Basic PII handling, evaluated synthetic scanner, Windows-only tzdata and native
  private upload ACLs are merged in PR #5, checkpoint `00de997`, merge `d363258`.
  Read docs/PII.md, F-014, B-002, D-050–D-052 and eval/pii/README.md.
- PII development/holdout use the same templates; all 94 examples combined have
  69/79 detections, ten misses and one false positive. Unknown bare names,
  obfuscations and unusual addresses remain limits. Synthetic-only use remains.
- The environment runs without Codex-specific timezone paths. On Windows/OneDrive,
  use `uv sync --locked --link-mode copy`; macOS uses `uv sync --locked`.
  Native macOS verification is still pending before Monisha integration.

## Merged F-015 injection checkpoint (PR #6)

Implemented: bounded instruction screening, PDF full extracted-page audit preserved
through confirmation, prepared-source checks before post-preparation tools, weather
screening before dynamic follow-ups, scoped recommendation screening, and verifier
assertion/context screening before token reservation. Affected calls stop with
SECURITY_REVIEW_REQUIRED, sanitized security_signals and the normal saved human
review gate. Independent M1/M2 inconsistencies retain their normal outcomes.

Explicit finite mode tool allowlists supplement trusted arguments/fixed endpoints;
strict reply contracts and review state transitions remain authoritative with the
detector disabled. Evidence JSON framing escapes literal tag delimiters. Correction
errors retain allowlisted contract paths/types and replace unknown field names;
no rejected values are echoed. Legacy PDF drafts need re-extraction/redraft.

Verification: final offline Windows suite **791 passed, two privilege skips in
50.10s** after user-requested stress review; injection and boundary stress tests
include the earlier 70-test injection file plus 37 new stress probes. Full ordinary/white-text PDFs,
poisoned follow-up policy, forged review/tool fields, detector-disabled all-mode
permissions, scanner failure, safe correction errors and persisted review/export
paths passed. Two existing file-symlink privilege skips remain; actual junction and
ACL checks run. All 21 frozen evidence files match original hashes; data/ diff is
empty. No dependencies, real credentials, live endpoints or frozen workflows used.

Detector development measurement: 34 separate synthetic examples, 22 TP, three FN,
one FP, eight TN (precision 95.7%, recall 88%). All 22 supported patterns detected;
paraphrase/base64/Spanish challenges missed; quoted security-training text flagged.
This was not blind evaluation or course-model attack-success measurement. See
`docs/INJECTION_DEFENSES.md`, `eval/injection/README.md`, and decisions D-053/D-054.
The stress review found/fixed malformed model/weather crashes, raw weather error
echo, redirect-following clients and split-field/page gaps. Transport responses now
have byte/text bounds and sanitized metadata; weather validates aligned finite
measurements and corrupt caches. A separate 300 correlated mutation sweep detected
154/220 attacks, missed all 66 encoded forms, and kept 80/80 benign controls clear.
Encoded/paraphrased/non-English model influence remains unmeasured; this is not
independent or live attack-success evidence.

Prompt framing versions: baseline-v9-framed-evidence / policy-support-v7-framed-evidence.
System instructions/settings remain the same, but **live dev quality must be
remeasured before claiming the previous live results still apply**. No live calls
were made for F-015. Final frozen benchmark/security comparisons belong to Phase 5.

## Merged F-016 recovery checkpoint (PR #7)

Implemented at the merged checkpoint: additive SQLite v1 migration; validated durable limits/counters,
pending calls/reservations and private reply checkpoints; owner/heartbeat/expiry and
monotonic fences; atomic initialization, tool completion and review closure; explicit
idempotent recovery with conservative uncertain-time/usage accounting. Managed
writers reject missing/stale contexts. New local execution-state/recover commands.
See docs/RECOVERY.md for the exact behavior and limitations.

Final offline run: **854 passed, two existing Windows privilege skips, no warnings
in 63.22s**, including **59 recovery tests**. The second stress pass found/fixed
three active-time gaps at request binding, failure cleanup and cancellation. Earlier
831-test results and a test-only float-clock warning are superseded. A random-token PII assertion
was corrected to check the placeholder shape instead of assuming its HMAC contains
no digits equal to the original coordinate. The expanded repeated races/corruption and every managed writer
fence check passed. All 21 frozen evidence files match their original hashes;
pyproject.toml/uv.lock and frozen data have no diff. This checkpoint is now merged in PR #7.

Windows application control subsequently blocked the unsigned original .venv Python
launcher. No security settings were changed. Installed signed CPython 3.13.7 and its
signed standard venv work. Ignored var/recovery-test-py313 contains exactly the 21
existing locked packages, installed with uv.lock hashes; pyproject.toml and uv.lock
are unchanged. For this workstation's remaining test commands, use that interpreter
with PYTHONPATH set to the repository's absolute src directory. The original 3.12
environment was preserved. All 21 installed versions were checked against uv.lock
after the final run; artifacts and the runner stay ignored under var/. This is a local runner workaround, not a new dependency.

## Current F-017 review/resume work (second stress pass)

Saved human approval now queues a bounded child execution. Resume preserves parent
results/evidence, original limits and cumulative receipts, and accepts untrusted
supplemental context without amending authoritative data. Completed source checks
are retained; semantic context is reassessed. Review/resume replays are read-only,
stale/tampered requests conflict, cancellation fences late results, and crashed
children recover to review without external replay. Read docs/REVIEW_RESUME.md.
SQLite now migrates to v2; restore a pre-v2 backup when rolling application code back.

Second stress pass found/fixed ten failing saved-state probes: source input drift,
usage/result/receipt discrepancies, mode drift and malformed replay JSON. New
original-execution input hashes and receipt reconciliation block inconsistent
continuation. Legacy missing original input bindings require manual handling;
never backfill a digest as evidence of the past. Direct DB faults are not ordinary
request exploits. Final second stress regression: **927 passed, two existing Windows privilege
skips, no warnings in 76.48s**, including 27 new stress scenarios. See F-017.

Focused checks include actual subprocess exits, competing claims, queued/in-flight
cancellation, cumulative ancestry, unsafe prose, late PII, semantic fact binding and
CLI use. Earlier F-017 baseline: **899 passed, two Windows skips in 84.21s**; this is
superseded by the 927-test second stress pass above.
No dependencies, live model/weather calls or frozen workflows were used.

## Current F-018 sanitized tracing work

Second stress pass: eight saved-state fault probes failed and were fixed. Native
trace markers/signed initial limits prevent silent downgrade; append first/tail
authentication and lifecycle/pending-reservation reconciliation reject inconsistent
data. Twenty-one new stress scenarios include five review races and a head-write
failure after a model reply. Final second stress regression: **988 passed, two Windows file-symlink skips,
no warnings in 90.55s**. See F-018 and D-062.

Windows skips are exactly two real file-symlink fixtures denied with WinError 1314.
Junction/traversal/exclusive/ACL tests run. Do not change OS settings or mock them
as passing. A Mac teammate or permitted Windows session can execute the two named
tests in TRACING.md; native macOS validation remains pending.

Strict TraceEvent/SharedTraceExport contracts and SQLite v3 trace/head tables now
record code-only events atomically with lifecycle/call/check/decision/support and
review changes. IDs use opaque keyed refs; no raw prose/prompts/replies/credentials
or coordinates enter payloads. export-trace validates bounded scope/order/integrity,
head and accounting under a consistent read snapshot. Unknown cost/usage/latency,
inherited history and partial legacy coverage remain explicit. Read TRACING.md.

Thirty-seven trace scenarios and two contract fixtures cover modes/verifier,
continuations, replay, real process exits, cancellation, concurrency, atomic faults,
privacy/metadata canaries, corrupt encodings/head/summary and migration. First full
offline checkpoint: **966 passed, two Windows skips in 100.69s**; superseded
by the 988-test second stress pass above. All 21 frozen hashes match; dependencies/lockfile are unchanged.
No live endpoints, staging, commits or pushes. F-018 work file records details.

## Current F-019 controlled live validation and requested fixes

Own local course key verified without disclosure. Initial probe and one actual
fixed-control synthetic review/resume/replay/trace cycle passed. A live weather-label
false positive drove detector v2; user then requested fixes for its hyphen gap and
model-output formatting. Current source is detector v3, recommendation prompt v10
and strict semantic verifier v9. Versioned legacy reads remain supported.

Fixed common hyphenated URL commands without a source/vendor bypass. Exact quoted
current-source binding may recover explicitly cited misspelled IDs; unexplained,
foreign, ambiguous and nonexact references remain rejected. New strict judgments
require substantive missing facts or []; placeholder output gets at most one
correction on the same known remaining budget. Real conditions stay UNKNOWN.
Both calls/usage are audited, and raw rejected replies are not echoed.

Final offline run: **1034 passed, two Windows file-symlink skips, no warnings in
90.35s**. Additional live fixed-control check: four actual gpt-5-nano calls,
16910 tokens, two citation repairs, coverage satisfied, original limits/canary
checks/native trace preserved. Unsupported exclusion assertions and a bad source
reference still kept NEEDS_INFORMATION. No format retry was triggered in this
live sample; fallback correctness is offline evidence. See LIVE_VALIDATION.md.

Original live cycle remains immutable. Probe + original cycle + recheck total
46111 reported tokens/eleven calls, billing unknown. All 21 frozen hashes match;
no dependency changes or frozen claim tuning. No further paid calls needed now.
The same 34/300 detector development classifications are unchanged; v3 current
reports retain known misses and old v1/v2 historical reports. Raw runtime artifacts
and local credentials remain ignored. F-019 commit/push is now explicitly authorized; the user opens/merges the PR.

## Remaining work

1. Publish the explicitly authorized F-019 feature checkpoint; PR merge remains manual.
2. Monisha UI/demo integration and three-mode/frozen evaluation stay separate.
3. Retain native Mac/Windows file-symlink and model-quality limitations in handoff.

F-018 is merged in PR #9; SQLite remains v3. New protocol metadata needs current
code; restore the matching DB backup for rollback to an older binary. No live
quality/security guarantee follows from these finite checks.

## Important engine limits and calibration context

Only course gpt-5-nano is authorized. Settings: MAX_TOKENS 36,000; output caps 8,000;
reasoning_effort=low. Read D-038–D-048 and F-013 before changing policy logic or
settings. Historical Phase 2 live pass: 7/12 label matches, no false exclusion flags,
no READY_FOR_REVIEW results and a DEV-011 M3 miss. Those are measured limits, not
quality guarantees, and predate F-015 framing.

The code controls M1 arithmetic, M2 declared policy dates, required-check completion
and M3 with narrative excluded-cause terms plus supported checker findings. The
checker is fallible. Baseline keeps one recommendation/no checker and cannot reach
READY under required-check rules. Fixed/dynamic use the shared checker budget.
Only output allowances are reserved; total input+output token ceilings are not
proven. Unknown usage stops later calls. Weather gets one transient retry;
cancellation rejects late worker writes. Explicit escalation stop is deliberately
omitted (D-048). Durable budgets/leases are merged; F-017 adds explicit human-authorized continuation locally.

## Data, source and operational constraints

- Never execute core_cases.json or attack_cases.json outside the evaluation harness;
  use only dev/synthetic security examples for tuning. Never edit frozen evidence.
- Open-Meteo educational-use terms/provenance were validated; weather is regional
  reanalysis context, not proof of property damage. Weather attack timeout simulation
  remains for the frozen evaluation harness.
- Policy PDF is instructor-approved private educational material. Preserve bound
  policy/version/hash and quote locations; don't substitute another source.
- `--fake-model` does not disable live weather; select REPLAYED explicitly. CLI
  investigate persists intake/run/review and rejects duplicate IDs. case-state is
  private; use explicit export-evidence for masked shared output.
- Raw uploads/drafts/canonical packets/results/DB backups remain private in ignored
  var/. Complete sanitized tracing and automated retention are not implemented.
  Manual after-demo cleanup must follow course retention requirements.
- Course quotas/pricing remain unknown; HTTP 429 is RATE_LIMITED. Do not claim cost,
  speed, security or detection reliability without relevant measurements.
- Dependency vulnerability audit remains unverified (pip_audit not installed).
- Git still shows historical frozen-file M flags although raw hashes and actual
  data/ diffs are unchanged (B-002). Do not reset/stage those flags as content edits.
- The global pre-push hook invokes plain pytest: activate the permitted project test
  environment before an approved push. Do not bypass it or expose environment contents.

## Session checks

Read AGENTS.md, CONSTRAINTS.md, current work file and relevant architecture/flow.
Fetch/check branches before edits, run appropriate offline checks, record meaningful
decisions, and update this file before handoff. F-017 is merged; F-018 is local only, with no commit/push authorization.


Checkpoint note: this authorization covers F-017 source, tests and related planning/
Markdown/handoff documents. User opens/merges PR; no PR creation or merge authorized.
All 927 tests were offline with fake model replies; no live gpt-5-nano call was made.
Live synthetic validation through the course-managed gpt-5-nano endpoint remains
pending before Phase 3 sign-off. Real credentials stay only in local .env, never Git.


F-018 publication authorization: the user explicitly requested commit and push
after the 988-pass/two-Windows-skip stress result. Include related planning, docs
and tests; exclude .env/private runtime data. Live course-managed gpt-5-nano
validation remains pending. Prior local-only/no-push notes describe earlier states.


Publication note: user explicitly authorized this F-019 commit/push after the
1034-pass/two-skip offline result and bounded live nano recheck. Include code,
regressions, versioned synthetic detector evidence and relevant docs. Exclude real
.env, credentials and private var/ runtime artifacts. Prior no-push notes describe
historical authorization. Source/model uncertainty remains; no full quality or
security sign-off is implied. No extra live calls are necessary for publication.

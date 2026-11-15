# Handover: read this first, every session

Last updated: 2026-11-15. Injection defenses are merged in PR #6 (`8f0b5d7`).
Local main was fast-forwarded to that merge before the current work.

**Active branch:** `feature/phase3-durable-recovery` (F-016 verified checkpoint;
commit/push authorized, not merged; user opens PR). Base: `8f0b5d7`.
Work: `docs/work/F-016-durable-recovery.md`.

## Current working agreement

The user requested the durable-recovery chunk, then explicitly requested another
careful stress pass. The user has now explicitly authorized this F-016 commit/push
on 2026-11-15. Prior local-only notes are historical; no unrelated publication is
authorized. The user opens/merges PRs;
never merge automatically. One work-package branch and no teammate overlap.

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

## Current F-016 recovery work

Implemented locally: additive SQLite v1 migration; validated durable limits/counters,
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
pyproject.toml/uv.lock and frozen data have no diff. This verified checkpoint commit/push is approved; PR merge remains with the user.

Windows application control subsequently blocked the unsigned original .venv Python
launcher. No security settings were changed. Installed signed CPython 3.13.7 and its
signed standard venv work. Ignored var/recovery-test-py313 contains exactly the 21
existing locked packages, installed with uv.lock hashes; pyproject.toml and uv.lock
are unchanged. For this workstation's remaining test commands, use that interpreter
with PYTHONPATH set to the repository's absolute src directory. The original 3.12
environment was preserved. All 21 installed versions were checked against uv.lock
after the final run; artifacts and the runner stay ignored under var/. This is a local runner workaround, not a new dependency.

## Remaining Phase 3 work, in order

1. Publish the approved F-016 checkpoint; the user opens/merges its PR before the next work-package branch.
2. Actual review/resume: REQUEST_MORE_EVIDENCE still records a question/state only.
   Implement controlled continuation using saved remaining limits and scoped new
   execution; never silently rerun the original immutable investigation.
3. Complete sanitized exportable tracing and final integrated fault/security checks.
   UI/integration and full comparative evaluation follow later.

F-016 recovery returns interrupted work to review without I/O. It does not provide
automatic same-step replay or a controlled more-evidence execution yet. Pure local
preparation before durable initialization may repeat; no model/weather is called
there, and its pre-initialization time has no cross-process journal. Unknown or
legacy budgets cannot be invented. These are explicit current boundaries.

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
omitted (D-048). Durable budgets/leases are now in local F-016 work; executed review/resume remains incomplete.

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
- The global pre-push hook invokes plain pytest: activate the project .venv before
  an approved push. Do not bypass it or expose environment contents.

## Session checks

Read AGENTS.md, CONSTRAINTS.md, current work file and relevant architecture/flow.
Fetch/check branches before edits, run appropriate offline checks, record meaningful
decisions, and update this file before handoff. The current F-016 checkpoint commit/push is approved; PR merge remains manual.

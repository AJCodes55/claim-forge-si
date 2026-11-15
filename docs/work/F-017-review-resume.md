# F-017: Human-authorized review and bounded continuation

Status: DONE; second stress pass verified, checkpoint commit/push explicitly authorized
Started: 2026-11-15 · Rollback: `fa15caf` (PR #7 merged)
Branch: `feature/phase3-review-resume`
Requirements: PLAN 3G/3H, SRS FR08/FR11/FR18.

## Scope

Save a validated follow-up queue atomically with human review. After restart, claim
one linked child execution, inherit the original limits/cumulative accounting and
completed evidence without repeating initial preparation or successful weather.
Accept optional untrusted human context without changing authoritative invoice,
location, policy or declarations. Explicit enum checks/saved gaps choose tools;
source/question prose never becomes permissions. Unknown/exhausted allowance
blocks approval before dispatch. Original runs/results remain immutable and linked.
Idempotent resume/review, stale/concurrent requests, cancellation, crash recovery,
scope/PII/injection and budget stress tests are required. No dependencies/live
endpoints/frozen workflow runs. Comprehensive tracing is the next chunk.

## Implementation and verification

- Approval, saved selected checks and original allowance queue atomically with review.
- Resume claims one deterministic child and scopes copied evidence/receipts to it;
  origin_run_id distinguishes inherited calls from new operations. Parent packet,
  result and audits remain immutable. One replan and all original cumulative limits
  carry forward, including tokens/reservations and active time excluding human wait.
- Fixed enum plans select missing source work with saved arguments. Context-only
  reassessment accepts supplemental unverified human facts. Initial preparation and
  SATISFIED source checks are not rerun. Semantic status is assessed in current facts;
  original proofs stay historical. Narrative M3 guard/invoice/declarations stay fixed.
- Duplicate, changed, stale, competing, cancelled and crashed requests are bounded.
  Running replay requires explicit recovery; terminal replay returns stored result.
  Recovering a child closes the request at the same atomic review gate with no I/O.
  A fresh explicit approval may retry an interrupted read-only check within allowance.
- Actual prompts/exports mask new supported identities, including bare repetitions;
  fact audits bind scoped IDs/hash. Unsafe human/source text stops affected dispatch.
  No changes to detector rules or claims of complete detection.
- New CLI resume and continuation-state; three additive contract fixtures, v2 SQLite
  migration, explicit private-DB backup rollback notes and D-057/D-058 decisions.

Early full regression found two old direct _semantic_reply calls missing the new
argument; optional empty context restored compatibility. New synthetic checks also
cover audit overflow, changed invoice/approval/budget, late source injections and
post-response exhaustion. All test-only assertion/setup mistakes were corrected;
no requirements were weakened to make checks pass.

Verification uses the permitted signed Python 3.13.7 venv under ignored
var/recovery-test-py313 and the same locked packages. Commands:

```powershell
$env:PYTHONPATH = Join-Path (Get-Location) 'src'
& 'var/recovery-test-py313/Scripts/python.exe' -m pytest -q --tb=short
& 'var/recovery-test-py313/Scripts/python.exe' -m pytest -q tests/test_resume.py tests/test_verification.py --tb=short
```

Focused resume/verifier run: 71 passed; final affected resume/CLI check: 51 passed.
The resume file has 38 scenarios including four actual subprocess exits (factory,
pending model, pending weather and post-candidate), blocked-call competing claims,
cancellation with late result, restart, repeated ancestry, exhausted/unknown usage,
legacy approval reconstruction, malicious context, stable late PII and CLI handling.
All 21 original FREEZE hashes match; frozen data/pyproject.toml/uv.lock diffs are empty.
Final full offline regression: **899 passed, two existing Windows privilege skips,
no warnings in 84.21s**. The final changed CLI/payload paths also passed the
51-test affected run. No staging, commit, push or merge occurred.

## Pick-up notes

No commit/push yet. User approves checkpoints explicitly; PRs are manual.
Next chunk: comprehensive sanitized traces and integrated Phase 3 closeout checks.
Native macOS, live course-model quality/cost and final comparison evaluation remain
pending. This is synchronous human-authorized local continuation, not a background
worker, exactly-once external delivery or a production security guarantee.


## Second stress pass (user request)

Rollback remains fa15caf; all F-017 work is uncommitted. Independently mutated
synthetic persisted state exposed ten failing probes: four claim-input drift
variants, counter/result and usage-receipt discrepancies, changed workflow mode,
and three malformed replay JSON variants. These are saved-state integrity/fault
tests, not evidence that ordinary request fields can modify the private database.
Bind the original validated ClaimInput to its durable execution, verify original
result/accounting/receipts and mode before approval/dispatch, and parse replay
receipts defensively. Preserve old records for reading; missing legacy input
binding cannot authorize new external work. Additional race/crash/transaction and
privacy checks follow before closing this checkpoint again.


### Second stress-pass result

**927 passed, two existing Windows privilege skips, no warnings in 76.48s**
with the permitted signed runner and unchanged lockfile. This supersedes the
899-test first checkpoint. Twenty-seven new stress scenarios cover four exact
source-field mutations, jointly changed counters vs immutable result, inconsistent
usage receipts, mode drift, malformed JSON replay, claim/final-queue transaction
aborts, five cancellation/recovery races, human wait vs setup active time, missing
legacy binding and no private input digest in shared exports. Added one additive
ExecutionRecord fixture for the original input binding; older fixture remains valid.
The first ten failing probes now pass. Existing 108 focused resume/recovery/stress
checks passed before the additional race/transaction/usage probes.

No frozen evidence changed (21/21 raw hashes verified); data/, pyproject.toml and
uv.lock have no content diff. GitHub main was freshly fetched and HEAD contains
its current commit (0 ahead/0 behind at session start). No endpoint calls, new
dependencies, staging, commits, pushes or merges. Comprehensive sanitized tracing,
native Mac verification and live course-model quality remain pending.

Original input binding is additive and private. Pre-binding legacy runs remain
readable and interruption-recoverable, but cannot authorize external continuation
without manual handling. Never compute a new digest from today's source row and
present it as an original execution binding. Direct SQLite fault probes establish
consistency checks, not security against a party able to rewrite the entire DB.


## Approved publication checkpoint

User explicitly authorized commit/push of F-017 after reviewing the 927-test
offline stress result. Publish this feature branch only; user opens/merges the PR.
Prior no-commit notes above describe historical authorization at those times.
All model responses were fake/offline. Live synthetic course-managed gpt-5-nano
validation is pending before Phase 3 sign-off; passing these tests is not evidence
of live model quality, cost or attack success. No .env or runtime data is included.

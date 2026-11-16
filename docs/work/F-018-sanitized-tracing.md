# F-018: Sanitized persistent event traces

Status: DONE; second stress pass verified, checkpoint commit/push explicitly authorized
Rollback: 490eee1 (merged PR #8) · Started: 2026-11-15
Branch: feature/phase3-sanitized-tracing
Requirements: PLAN 3E/3J and persistence gate; SRS persistence, SEC01/03/04, FR15/18.

## Scope and design

Persist typed, code-only trace events in the same transactions as execution,
review, source/check/audit/decision and recovery changes. Public references use
keyed opaque IDs; no arbitrary text, raw arguments/prompts/replies, coordinates,
reviewer IDs/reasons or credentials in trace payloads. Case/run routing columns
stay private like the rest of SQLite. Hash-linked keyed event integrity, validated
scope and consistent bounded read snapshots detect independent record corruption.
No authentication claim against an attacker able to rewrite the whole private DB.

Add v3 SQLite migration, strict event/export contracts, explicit export-trace CLI,
unknown cost and truthful legacy/partial coverage. Initial preparation is identified
as pre-journal work; inherited calls are marked and not replayed as new operations.
Capture model/prompt version from trusted code, usage and reservation/stop counters,
call/check/evidence linkage and observed wall duration separately from active time.
Human waiting stays outside the budget. No hidden reasoning or freeform summaries.

Verify privacy with synthetic secret/PII canaries, scopes/corruption/atomic rollback,
restart/cancel/recovery and review/resume chains, duplicate actions, timing and
unknown usage, legacy migration and CLI. Full offline regression before completion.
No dependencies, live model/weather calls, frozen workflows, commits or pushes.
Live course-managed gpt-5-nano validation remains pending after this chunk.

## Implementation and verification

- TraceEvent/SharedTraceExport contracts plus two synthetic contract fixtures.
- Additive SQLite v3 run_traces/run_trace_heads migration. Code-only payloads use
  stable domain-separated opaque refs, an HMAC chain and separately stored head.
- Existing lifecycle journal feeds run/review/recovery/failure/cancel events.
  Durable adapters record bound calls/known completions/unknown outcomes in their
  owning transactions; preparation and initial checks are explicitly snapshots.
- Managed checks, workflow decisions, support assessments and human review append
  atomic events. Identical action replay does not duplicate them. Failed trace
  writes roll back original work. Inherited calls are not emitted as new work.
- Read snapshots validate typed rows, scope/order/chain/head, usage/reservations,
  counts and terminal counters. Corrupt binary fields return generic conflicts.
  Native/partial-legacy coverage, pending reservations and unknown pricing/usage
  stay explicit; no fabricated preparation/interruption latency or hidden reasoning.
- export-trace CLI and docs/TRACING.md explain the safe argument projection,
  opaque evidence linkage/private UI adapter, migration/rollback and limits.

Focused tracing/contract run: 85 passed before later binary/summary probes.
Final focused trace file: **37 passed in 9.73s**. Covers all modes, real semantic
checker/audit events, human child ancestry/replay/restart, four actual subprocess
exit sites, cancellation, simultaneous committed-prefix exports, failed SQL writes,
private text/model-ID canaries, ten row/head corruption variants, mutable summary
corruption, read snapshot ownership, event bounds, native/legacy migration and CLI.
Initial broad recovery/resume/CLI regression: 99 passed. First full run: 958 passed,
two Windows skips; later binary/summary checks supersede that earlier checkpoint.

**Final full offline suite: 966 passed, two existing Windows privilege skips,
no warnings in 100.69s.** Command (permitted signed CPython 3.13.7 runner, exact
existing locked packages; original unsigned launcher remains preserved):

```powershell
$env:PYTHONPATH = Join-Path (Get-Location) 'src'
& 'var/recovery-test-py313/Scripts/python.exe' -m pytest -q --tb=short
```

All 21 original FREEZE hashes match; data/, pyproject.toml and uv.lock diffs are
empty. Whitespace check passed. No dependencies, credentials, live model/weather
calls or frozen workflow executions. No staging, commits, pushes or merges.

## Pick-up notes

F-018 is complete locally on feature/phase3-sanitized-tracing. User must explicitly
approve its commit/push; user opens/merges PR. Live synthetic course-managed
**gpt-5-nano** validation is next before Phase 3 sign-off. Native Mac verification,
full comparison evaluation and UI/demo integration remain pending. No guaranteed
production security, arbitrary-PII detection, full legacy history, database
attacker authentication, total-token ceiling or exactly-once delivery is claimed.


## Second stress pass (user request)

Rollback remains 490eee1. Eight independently constructed saved-state faults
failed: lost native events+head reported as legacy; mutable status, stop reason
and limits contradicted signed history; lost pending output was unnoticed; three
corrupt tail variants could be appended to or crash. Capture an original native
trace marker/limits, authenticate first/tail on append, bind summary lifecycle and
pending reservations, then rerun faults/races/privacy and full regression.
These are direct private-SQLite fault probes, not demonstrated request exploits.
The two Windows skips were independently confirmed as file-symlink creation denied
with WinError 1314; real directory-junction/traversal/exclusive/ACL checks still run.
No Windows privilege/settings changes are authorized or performed.


### Second stress-pass result

**988 passed, two Windows file-symlink skips, no warnings in 90.55s.** This
supersedes the first 966-test checkpoint. Command used the same permitted signed
runner and exact existing lockfile packages, with `pytest -q -rs --tb=short`.
Twenty-one new stress scenarios cover all eight original failures, erased native
marker, head failure after actual fake-model reply followed by unknown-usage
recovery/replay, genuine pre-trace recovery, five competing human-action races and
five additional binary/start-boundary corruptions. One additive ExecutionRecord
fixture captures the native marker; existing legacy fixtures remain valid.
Tracing/contracts focused run: 104 passed before the final eleven stress probes;
final standalone stress file: 21 passed in 3.04s. The two named symlink checks were
independently rerun: 29 file/intake tests passed, two fixture-privilege skips.
TRACING.md names those tests and the cross-platform rerun command. Actual directory
junctions, traversal, exclusive-file collision and Windows ACL assertions ran.
No file-symlink fixture success, elevated Windows privilege or native Mac run is
claimed. No Developer Mode/UAC/security setting was changed.

All 21 frozen hashes match. data/, pyproject.toml and uv.lock have no diff. No live
model/weather, credential access, staging, commit, push or merge. Ready for user
review; only explicit user approval authorizes the checkpoint publication.


## Approved publication checkpoint

User explicitly authorized this F-018 commit/push after the 988-pass offline stress
result. Publish feature/phase3-sanitized-tracing only; user opens/merges PR. Prior
no-push notes are historical. Live synthetic course-managed gpt-5-nano validation
is still pending; no real credentials, .env, runtime data or frozen data edits
are included. No whole-Phase-3 or live-model sign-off is claimed.

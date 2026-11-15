# F-016: Durable budgets, execution ownership and interruption recovery

Status: DONE; VERIFIED CHECKPOINT COMMIT/PUSH APPROVED 2026-11-15; PR MERGE PENDING
Started: 2026-11-15 · Rollback point: `8f0b5d7` (PR #6 merged)
Branch: `feature/phase3-durable-recovery`
Requirements: PLAN 3F/3H/3I and persistence gate; SRS FR08/FR11/FR12/FR18.

## Scope

Persist validated versioned limits, counters, pending tool/model attempts and output
reservations before dispatch. Use heartbeat/expiry and fencing tokens; current case,
invoice and run bindings must hold inside write transactions. Atomically commit
tool evidence/checks and call completion, model usage/response checkpoints and final
review gate. Expired-worker recovery preserves evidence, conservatively accounts
unknown calls/time and returns to review without automatically repeating I/O.
More-evidence execution and comprehensive shareable tracing are the following chunks.

Additive SQLite migration; legacy runs remain readable, but cannot invent missing
recovery budgets. No new dependencies, frozen-case execution, real data, live calls,
commits or pushes. Preserve historical frozen-file Git flags (no actual data diff).

## Verification plan

- Baseline: 791 passed, two existing Windows privilege skips (47.37s).
- Faults before/during I/O, after response/before commit and before review commit.
- Restart, unknown token usage, active-time conservation, exhausted budget recovery.
- Live lease denial, expiry takeover, heartbeat, stale worker writes, cancellation.
- Multi-connection conflicting recovery, idempotency/reused keys, scope/corruption.
- Atomic rollback of state/evidence/checks/reservations; legacy and future schemas.
- Full offline suite and frozen byte hashes before closeout.


## Implementation and interim checks

- Durable service path, guarded storage writers, explicit recovery/status CLI and
  schema fixtures implemented. Original migration/source/evidence preserved.
- Real child exits cover dispatch, model/tool/review transaction seams and post-commit;
  multi-connection takeover, stale callbacks, preserved findings and budgets tested.
- Earlier full regression: 831 passed, two Windows privilege skips (50.60s). The
  test-only float-clock serializer warning was corrected; the second pass is pending.
- Existing randomized PII assertion flaked when an HMAC happened to contain "32";
  assertion now validates the LOCATION token shape while checking money/quantity
  preservation. No scanner rules/data changed.
- User requested another precise stress pass: expanded to 14 corruption scenarios,
  ten recovery/replay races and three cancellation/recovery races, plus guards on
  every managed writer. One probe fixture needed explicit check_name=None.
- Windows began blocking unsigned .venv/Scripts/python.exe via application control.
  Signed installed Python 3.13.7 and a standard signed venv are permitted. Restored
  only the existing exact 21 lockfile packages with hash verification under ignored
  var/recovery-test-py313. No policy changes, dependency additions, environment-file
  edits, lockfile edits or original venv deletion. Final tests use this runner and
  the repository src through PYTHONPATH. Initial targeted rerun: three passed.


## Final second-pass verification

- The three new accounting probes initially failed: binding moved heartbeat without
  active charge; failure cleanup lost uncheckpointed time; cancellation lost its
  in-flight interval. All three were fixed and their regressions pass.
- Fourteen corrupt/incompatible state variants fail closed without changing case
  state or leaking the private test canary. Repeated races: ten recovery/replay
  runs and three cancellation/recovery runs. Every managed writer rejects an old
  worker context after takeover. Completed model/tool evidence and findings survive.
- Actual child exits cover before/during dispatch, inside model/tool/review commits,
  after model/tool completion and after review commit; SQLite rollback/replay checked.
- Signed CPython 3.13.7, exact lockfile packages: **854 passed, two existing Windows
  privilege skips, no warnings in 63.22s**. Focused recovery file has **59 tests**.
  Local ignored machine report: var/recovery-final-tests.xml. No live source/model
  requests were made (only hash-verified installation of existing locked packages).
- All 21 frozen files match original SHA-256 records. Frozen data, pyproject.toml
  and uv.lock have no content diff; the separate PII/injection detector/data are
  unchanged. Historical frozen Git M flags remain only a metadata issue.
- Docs/RECOVERY.md, architecture/flow, decisions D-055/D-056 and handover updated.
- No staging, commit or push. No new dependencies, policy changes, `.env` edits,
  discarded user data or production deployment.

## Pick-up notes

Review the local F-016 checkpoint and request publishing only after user approval.
Recovery deliberately stops at human review without blindly repeating I/O. Next:
execute REQUEST_MORE_EVIDENCE as a bounded controlled continuation using saved
remaining limits, followed by comprehensive sanitized/exportable traces. Pure local
preparation before durable initialization can repeat without a cross-process time
journal; interrupted legacy runs without original reservations need manual handling.
Uncertain crash time may be overcharged; exactly-once I/O and hardware fault immunity
are not promised. Native macOS verification and live integrated model evaluation
remain pending. The original unsigned launcher is OS-blocked on this workstation;
use the documented signed runner for local checks without changing security policy.


## Publication authorization

The user explicitly requested committing/pushing this checkpoint on 2026-11-15.
This supersedes prior local-only notes for F-016 only. Include implementation,
contracts, tests and related planning/handover files; exclude environment files,
private runtime artifacts, local signed test environment and frozen evidence.
PR creation/merge remains with the user; next work package follows the merge.

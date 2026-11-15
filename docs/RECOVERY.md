# Durable execution and interruption recovery (F-016)

This feature is local on `feature/phase3-durable-recovery`, based on merged PR #6
(`8f0b5d7`). The user approved this verified checkpoint commit/push on 2026-11-15; PR merge remains manual. Synthetic-only use remains required.

## Supported behavior

The persisted investigation service stores execution ownership, original limits,
active-time checkpoints, pending output reservations and unique call attempts in
SQLite. It checks ownership again inside writes. An explicit recovery operation
can take over an expired or failed execution and save its available work at the
human review gate. It never automatically repeats a completed or uncertain call.

Recovery is distinct from a human request for more evidence. Executing a controlled
continuation from review, using these saved limits, is the **next** Phase 3 chunk.
Complete shareable event tracing follows that. This feature supplies the durable
accounting/fencing foundation; it does not claim automatic workflow replay.

## State and migration

`storage.db.connect` performs an additive SQLite `user_version` 0 → 1 migration:

| Table | Stored information |
| --- | --- |
| `run_execution` | Case/run/invoice/version/packet binding; owner/fence; status; heartbeat/expiry; versioned original limits/counters/reservations; optional validated result checkpoint. |
| `execution_calls` | Unique scoped reservation ID; operation; owning fence; PENDING/COMPLETED/INTERRUPTED_UNKNOWN; timing; output allowance; request hash; exact adapter attempt/evidence references; bounded private model reply checkpoint. |
| `execution_events` | Fixed event codes, case/run/fence and timestamps. No prompts, arguments, source prose, credentials or hidden reasoning. |

Contracts are `ExecutionLimits`, `DurableBudgetState`, `ExecutionRecord` and
`ExecutionCall`. Their independent versions are validated on reload; scope, packet,
call counts and evidence references are rechecked. Unknown/corrupt versions fail
with a recovery message rather than new default budgets. Optional additive fields
keep existing 2.3.0 application records readable. New stop values need the new
application binary; this does not promise forward compatibility with old binaries.

Existing case/evidence/result tables are not rewritten. Existing legacy runs remain
readable, but interrupted legacy runs lack trustworthy original reservations and
cannot use automatic durable recovery. No migration invents that information.
Future SQLite versions are rejected before changing the schema. Foreign keys,
WAL, FULL synchronization and a bounded busy timeout are enabled per connection.
Nested storage operations use savepoints: inner helpers cannot commit their
outer case/tool/recovery transaction. Hardware/storage/OneDrive failure semantics
are not established by the process-crash tests.

## Ownership and atomic boundaries

1. Validate confirmed intake and perform the existing pure local arithmetic/policy
   preparation. This phase makes no model/weather calls. A process exit before
   durable initialization leaves intake VALIDATED and may repeat this local
   preparation; pre-initialization work has no cross-process active-time journal.
2. In one transaction, claim the case version, create its sealed evidence run,
   seed required checks, save preparation receipts and acquire execution ownership.
   A crash inside initialization rolls the whole claim back. Competing starts may
   duplicate pure preparation, but only one owns the case and dispatches calls.
3. Every model/tool reservation updates the durable counters and creates PENDING
   **before dispatch**. Bind the request hash and deadline before I/O. Only hashes
   are stored for arguments/prompts; raw arguments are not logged in this journal.
4. External I/O occurs outside SQLite transactions. Heartbeats occur at budget
   checkpoints. A synchronous call's lease is extended to cover its declared
   remaining timeout plus five seconds of grace, with a 30-second checkpoint lease
   by default. No background heartbeat thread is needed for this bounded local
   execution model. A worker already past expiry cannot renew itself.
5. On return, check owner/fence, lease, case/run/invoice/version and saved counters.
   Weather evidence, its check revision, attempt/evidence links, counter checkpoint
   and COMPLETED receipt commit together. Local policy follow-up evidence/checks
   likewise commit with their receipt. Model reply/usage/counter settlement commits
   with its receipt; a budget-exhaustion exception is propagated **after** settlement
   commits. Later semantic audits remain separately fenced and restart-safe reads.
6. Save the final validated result checkpoint, then atomically persist the immutable
   result, review-state snapshot and released/fenced REVIEW execution. Known failures
   release/fence FAILED execution without erasing prior evidence. Cancellation
   atomically fences the execution and marks pending work unknown; late responses
   cannot overwrite the case or append evidence/checks/audits/results.

Managed evidence/check/assessment/decision/result writers require the current
execution context. Matching case/run IDs alone are insufficient. A closed or
superseded worker is rejected inside the write transaction. Standalone legacy
engine fixtures without execution records retain their existing behavior; do not
present that lower-level fixture path as a durable service run.

A reservation that reaches its deadline before any request is bound is completed
as `NOT_STARTED`; it consumes no reported usage. Its attempt/reserved-output totals
are not decremented. The call journal distinguishes it from a dispatched call.
Read-only adapter cache writes are outside run-state transactions; no exactly-once
external request or cache-write guarantee is made.

## Recovery algorithm and budgets

`workflows.recovery.recover_case` requires case/run ID, the expected current version
and a unique recovery action ID. In one transaction it:

1. Returns the recorded response for an identical recovery request. Reusing its
   key with a different payload conflicts. Keys also cannot collide with human
   review actions without a conflict.
2. Validates the saved case, execution, call journal and limits. A live lease cannot
   be stolen. Backward wall-clock movement refuses takeover. Failed executions
   released by normal exception cleanup can be recovered without waiting.
3. Changes owner and increments the fence; marks pending calls INTERRUPTED_UNKNOWN.
   Already completed evidence, checks, decisions, model receipts and audits remain.
4. Retains output reservations. Unknown model consumption sets usage to unknown,
   preventing further model allowance. Known token/tool/replan counts never reset.
   Charge saved active time plus the uncertain interval through lease expiry, not
   unlimited downtime after expiry. This deliberately can overcharge a crash and
   exhaust the active budget; it cannot infer the actual process death instant.
5. Preserves a validated candidate's findings/warnings when available, or uses only
   saved supported assessments and deterministic arithmetic/declarations otherwise.
   Unparsed model replies remain in the **private** journal, never invented as
   validated findings. Weather comes from the current saved weather check.
6. Rescreens source security signals, adds required-check gaps and the recovery
   uncertainty, and saves AWAITING_REVIEW. No recovered run automatically becomes
   READY. Independent M1/M2/M3 inconsistency rules retain their meaning; interruption
   alone does not establish fraud. Result/state/closure/action response commit
   together, so a lost client response can safely repeat the same recovery request.

Output reservations remain a bounded-output/accounting control, **not** a proven
hard input-plus-output token ceiling. Token usage above the allowance records the
observed usage and a stop, rather than hiding it. No model call is made by recovery
or budget fallback. Explicit future continuation must consume the saved remaining
limits; this API cannot accept larger replacement limits.

Lease timestamps assume one trusted local host clock. Process-local monotonic
timestamps are never restored as though comparable across restarts. Human waiting
at a closed review gate is not added to active time. There is no multi-host lease
service, background watchdog, process sandbox or guaranteed cancellation of an
already transmitted HTTP request. A late callback is fenced even if its transport
outlives its requested timeout.

## Local commands

```bash
uv run adjudicator execution-state --case-id CASE-ID --run-id RUN-ID
uv run adjudicator recover --case-id CASE-ID --run-id RUN-ID --expected-version 2 --action-id recover-001
```

`execution-state` omits lease-owner tokens, source arguments and model reply bodies.
It shows original limits, checkpoint counters, pending allowances and receipt IDs.
Its remaining active-time figure is explicitly **at the checkpoint**; recovery
charges any uncertain interval. This is a trusted local operational interface,
not a hosted authentication API or a replacement for masked sharing.

`recover` has no force option and no model/source credentials requirement. Refresh
the current case version first; a live lease must expire or be released. Its result
JSON is canonical/private like the investigation result. Use `export-evidence`
for an explicitly masked shared result. Raw SQLite/WAL/SHM files and backups remain
ignored private runtime data, subject to the project's after-demo retention rules.

## Verification

Run `uv run pytest -q tests/test_recovery.py` and the full offline suite. Recovery
tests terminate actual child Python processes with live SQLite connections before
dispatch, during calls, inside tool/model/review transactions and after review
commit; they do not rely solely on Python exception cleanup. Other checks cover
concurrent starts and recovery, heartbeat/expiry, stale callbacks, cancellation,
unknown/exhausted budgets, action rollback/replay, corruption, schema migration,
no raw operational output and preserved shared-export findings.

These tests use synthetic inputs, fake model replies and replayed/mock weather.
No frozen claim/attack workflow, live source/model call or native macOS validation
is implied. Native macOS testing, controlled more-evidence execution and complete
sanitized exportable tracing remain later work.


## Second stress pass and final checkpoint

The additional pass reproduced and fixed three active-time accounting defects:
request binding advanced heartbeat without charging its interval, failure cleanup
omitted work since the last counter checkpoint, and cancellation omitted uncertain
in-flight time. Binding now preserves the accounting heartbeat; failure records
process-observed active time without adopting rolled-back usage changes; cancellation
charges through cancel/expiry once. Repeating cancellation does not charge again.

Final result: **854 passed, two existing Windows privilege skips, no warnings**
(63.22s), including **59 focused recovery tests**, fourteen corruption variants,
ten recovery/replay races and three cancellation/recovery races. These are finite
synthetic offline checks, not live API or hardware-failure guarantees.

An OS application-control block affected the original unsigned Python 3.12 venv
launcher during the follow-up. Tests completed on installed signed CPython 3.13.7
and its standard signed venv with exactly the existing 21 lockfile packages/hashes.
The old environment and security settings were preserved; no dependency/lockfile
change. This workstation's runner/JUnit report are ignored under var/. The feature
has now been approved for checkpoint publication by the user; prior local-only notes are historical.

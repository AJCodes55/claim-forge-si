# Sanitized persistent traces (F-018)

## Usage and interface

```bash
uv run adjudicator export-trace --case-id CASE-ID --run-id RUN-ID > trace.json
uv run pytest -q tests/test_traces.py
```

Python integration: `storage.traces.export_trace(conn, case_id=..., run_id=...)`
returns a JSON-compatible SharedTraceExport. The service takes one read snapshot;
it does not change state, dispatch work or commit a caller-owned transaction.
The CLI opens the configured private database; normal schema migration may occur
on connection. CLI output is a standalone safe event artifact, separate from
`export-evidence` (which contains masked claim/source content). Use private service
adapters to resolve source records for the UI; the shared trace deliberately has
no reversible ID mapping or canonical source text.

## What is recorded

TraceEvent v1 uses only fixed typed fields and enums, never a free-form details
object. Events include original run start, preparation snapshots, call reservations,
dispatch/completion/unknown outcome, check snapshots/revisions, trusted decision
categories, support assessments, recovery, failure, cancellation, saved review gate
and human accept/override/more-evidence actions. Parent/action/call/attempt/evidence
references use separate keyed HMAC domains. A root packet's key makes repeated
references stable across its human continuations without exposing caller-chosen
names embedded in IDs. Different roots cannot be joined by their opaque refs.

Every event has case/run references, sequence, server-observed timestamp and mode.
Relevant events carry cumulative counters, stop reason, check/status, original vs
inherited history, state transition/version, safe operation/argument policy, model
and prompt version, reserved output, known token usage and observed duration.
The argument projection describes MASKED_EVIDENCE, SAVED_WEATHER_LOCATION_TIME,
BOUND_POLICY_CHECK (including its fixed check enum), or LOCAL_PREPARATION. Exact
coordinates, time arguments, query/narrative prose and arbitrary URLs are omitted.
Trusted exact prompt templates identify recommendation/verifier versions; unfamiliar
templates/models are OTHER. Unfamiliar model identifiers get an opaque model ref,
never their raw text. A model metadata field cannot smuggle a secret into a trace.

Run summary includes current execution status/limits, cumulative counters,
run-local counter deltas, inherited call count, parent ref, pending output
reservations, unknown-usage flag and stop reason. This status describes the execution
lease (REVIEW means execution closed at the saved review gate); later human review
state is captured by HUMAN_REVIEW events. A queued child has no execution history
until resume claims it. Parent review history is queried separately from child work.

## Privacy and integrity boundaries

No raw prompt, model reply/reasoning, source/narrative text, human question/reason,
reviewer identity, credential, endpoint, exact coordinate or input hash is stored
in trace JSON or exported. Numeric accounting and enum categories remain usable.
Application-defined summaries are category codes, not hidden model reasoning.
Structural omission and opaque IDs do not depend on the heuristic PII detector.
The detector's existing limits still apply to other model/evidence paths.

SQLite routing columns retain private canonical case/run IDs, just like existing
source tables; the entire database/backups remain private under ignored var/.
This feature does not sanitize the canonical database or replace retention controls.

Trace rows and a per-run head commit in the same transaction as the action they
observe. Rows are appended by application code; hashes chain each row to its
predecessor and scope. The separate head detects lost final/all events as well as
middle gaps. Export validates schema, row encodings, scope, sequence and chain/head,
then reconciles mutable counters, pending reservations, original limits, lifecycle
status and stop reason with the receipts and signed checkpoints. Appends authenticate
the original start and current tail before extending them; complete chain validation
still occurs on export. These checks do not prove that every prior business event
was captured before tracing existed.
Corrupt or overlarge history fails with a controlled conflict, with no raw fallback
or silent truncation. The bound is 4096 events per run; exceeding it aborts the
owning write transaction. This is fault detection, not authentication against an
attacker who can rewrite the database, packet masking key and all integrity records.

Action replay returns saved responses and adds no duplicate events. Trace failure
rolls back the corresponding state/evidence/call write. Reservations/dispatch are
saved before I/O; completion is saved with receipts and observed accounting.
Cancellation/recovery record interrupted calls as UNKNOWN and keep uncertainty.
Existing execution fences protect managed check/decision/audit traces as well.

## Timing, usage, inheritance and missing history

Sequence is authoritative transaction order; wall timestamps can move backwards.
Completed call durations are wall time from reservation to completion, including
local overhead, not isolated API latency. Interrupted calls and preparation have
unknown duration; no elapsed downtime is labeled API latency. Unstarted reserved
model calls are explicitly NOT_STARTED with known zero usage. Active budget
counters are cumulative and exclude human waiting; recovery can conservatively
charge uncertain active work. Exports during a call show a committed prefix plus
pending reservations, not a fabricated completion.

Copied parent calls are counted as inherited history; they generate no new dispatch
or preparation-completion events. Run-local deltas avoid double-counting cumulative
usage. Human child runs remain separate from initial benchmark modes.
Initial preparation happens before durable ownership: preparation events at run
start are snapshots, not proof of cross-process atomic preparation or measured
per-tool preparation latency. Existing pre-initialization limitations remain.

Cost is always null and pricing_status UNKNOWN until verified pricing provenance
and accounting exist. Missing token usage stays null; counts/reservations remain
visible. No total input-plus-output token ceiling or exactly-once delivery claim.

New runs capture trace_version in their original ExecutionRecord and record the
original numeric limits in their signed RUN_STARTED event. Missing native history
or marker is corruption; it cannot silently downgrade to legacy. Existing genuine
pre-trace runs lacking this marker/history are PARTIAL_LEGACY, even
when a later recovery/review appends events. Old call journals are not converted
into invented historical events. Native coverage is per run; a native child can
inherit calls from a parent with missing trace history. It does not certify the
full ancestor history or completeness of pre-journal work.

## Migration, validation and next work

SQLite user_version 3 adds run_traces and run_trace_heads without rewriting source
records. Versions 0/1/2 migrate transactionally; future versions reject. Keep a
private pre-v3 backup before opening a working DB. Rolling code back to 490eee1
requires that corresponding backup or a separate disposable DB, not deleting trace
tables or altering the version stamp on a live database.

Verification uses only synthetic/offline model replies. Tests cover all modes,
actual verifier/audit events, human continuation/replay, real process exits at four
boundaries, cancellation, concurrent read prefixes, transaction rollback, private
canaries, unknown model metadata/usage, row/head/summary corruption, scope, CLI and
legacy migration. See F-018 for final results. All 21 frozen sources are unchanged.
Live course-managed gpt-5-nano validation, native macOS validation, full evaluation
and UI integration remain pending; this does not finish Phase 3 sign-off by itself.


## Windows test skips

The two conditional file-symlink fixtures currently fail to create links with
WinError 1314 (the account/session lacks symbolic-link creation privilege):

- tests/test_private_files.py::test_symlink_candidate_is_not_followed_or_deleted
- tests/test_intake.py::test_actual_symlink_artifact_is_rejected

Actual junction/root, traversal, exclusive creation/collision, wrong-case and Windows
ACL tests still run. They are not replacements for the missing file-symlink tests.
Run the two real file-link checks in a Windows session allowed to create symlinks
or on the teammate's Mac (the POSIX branch). Do not remove the skip, mock success
or change Windows security settings just to make a test count green. No privilege
or Developer Mode setting was changed in this work. Cross-platform command:

```bash
uv run pytest -q tests/test_private_files.py::test_symlink_candidate_is_not_followed_or_deleted tests/test_intake.py::test_actual_symlink_artifact_is_rejected
```

The tests exercise file-link rejection, not broad production security. Native
Windows and macOS have different platform-specific checks; report platform skips
explicitly rather than claiming identical OS coverage.

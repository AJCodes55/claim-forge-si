# Shared preparation and development runner (F-026)

Base: f63ffa9, merged protocol PR #16. Branch: feature/phase5-evaluation-runner.
This local checkpoint implements development-only comparison wiring, not final
model-quality evaluation. No live option, holdout execution, new dependency or
SQLite schema migration. macOS remains deferred. Do not commit/push until approved.

## Commands

```text
uv run python eval/comparison/protocol.py prepare
uv run python eval/comparison/runner.py dry-run var/evaluation/protocol-DIRECTORY
uv run python eval/comparison/runner.py dry-run var/evaluation/protocol-DIRECTORY --case-id DEV-001
```

On this host use the existing signed var/recovery-test-py313/Scripts/python.exe
instead of `uv run python` if Application Control blocks the uv launcher. Never
weaken OS security. The protocol v2 includes runner code hashes; v1/older source
bundles reject and must be regenerated. Editing pinned code/rubric changes hashes.

Only primary development inputs are eligible. A core/attack case ID rejects
before a client or run DB is created; unsupported --live/repetition flags reject.
PDF cases stay BLOCKED unless --pdf-review-workspace supplies a valid, confirmed
same-protocol checkpoint. F-028 copies confirmed development intake snapshots;
missing/pending reviews block and invalid supplied reviews fail. Grader reference invoice/label/rationale files are never substituted
into intake or prompts. The verifier reads grading only for artifact consistency;
the runner consumes verified input/task byte snapshots, not answer projections.
The command does not read .env or construct an OpenAICompatibleClient.

## Shared packet and state boundaries

Each development source gets one validated intake database and one shared
preparation. Preparation verifies confirmed invoice status, captures all exact
claim/invoice/version/declaration/PDF-screening facts, retrieves initial policy
passages and computes arithmetic once. A frozen process-local receipt binds the
serialized packet, private source digest, complete bound policy index and measured
preparation active time. Its process/PID-bound MAC rejects altered or foreign
receipts. The key and full packet are not exposed in reports, HTTP or model output.
This is local receipt integrity, not authentication against a host/code owner.

Every mode receives a SQLite backup of the same pre-investigation intake state,
with the original source_case_id. Run IDs and mutable ledgers/checks/leases/budgets/
traces belong to separate databases. Before transition/client creation, the private
investigate_case shared_preparation argument verifies current input/policy binding;
it checks again under the transition transaction. The common packet is decoded
fresh per mode and its seal checked; model logic cannot mutate the shared receipt.
After each run, the runner compares the stored packet JSON byte-for-byte with the
prepared serialization, including original timestamps and private masking context.
The intake database must remain VALIDATED with no evidence runs after all modes.

Each mode is charged the same original two preparation operations and shared
preparation active milliseconds; remaining active time and all subsequent calls
consume its original limits. Actual preparation occurred once and is recorded
separately in report source_groups, so the accounting allocation is explicit.
A preparation that already exhausted the allowance cannot dispatch a model call.
The normal CLI/API flow remains independently prepared by default; no caller can
submit a packet or preparation receipt through HTTP or model-authored tool args.

Receipts are private and process-local. A new debug command creates a fresh
session, not a retry of uncertain work. Crashed mode databases keep the existing
durable call/lease reservations; inspect and explicitly recover using the established
service, never rebuild/replay them automatically. The future frozen/live executor
must retain these stop/review boundaries and be reviewed separately before enabling.

## Partial policy declarations

PolicyDeclarations now accepts missing/null start and/or end dates, preserving
independent coverage/deductible facts. Existing complete-date JSON remains valid;
if both dates are known, end must still follow start. The schema version stays
2.3.0 because existing fields/payloads remain supported; nullable inputs are an
additive acceptance change. SQLite storage is unchanged. No old working DB records
are rewritten. Older application code cannot read newly authored partial records;
use isolated test storage or a consistent pre-change backup for code rollback.

Missing either date keeps POLICY_PERIOD UNRESOLVED. M2 cannot flag a fabricated
out-of-period date; a present deductible and retrieved clause can independently
satisfy POLICY_DEDUCTIBLE. Registry validation rejects a forged SATISFIED period
with missing dates. API and UI can save partial declarations; blank dates become
null, malformed nonblank dates reject, and zero money remains distinct from blank.
CORE-15/ATK-12 authored facts now fit the contract but remain disabled holdouts.

## Artifacts and interpretation

Every command creates ignored private var/evaluation/dry-run-SESSION storage:
- report.json: protocol/build/session IDs, planned/saved/blocked/failed counts,
  shared packet hashes, actual and allocated preparation counts/time, limitations.
- tasks.jsonl: STARTED and final status for every planned development task;
  BLOCKED PDFs stay visible and are not dropped from counts.
- per-source intake.sqlite3 and per-mode run.sqlite3/result.json: independent
  private state for debugging/audit. Full source/packet data stays private here.

Status SAVED_REVIEW means a fake workflow result reached the real human review
gate; it is not coverage approval or model success. A full development invocation
plans 36 tasks. With no confirmed PDF reviews, 30 structured mode runs save results
and six PDF tasks block; confirming one/two development PDFs enables three/six
additional fake mode runs. Invalid supplied reviews fail their three tasks. Reports carry
quality_metrics:false and model:fake-model; never put these outcomes into final
accuracy/latency/cost tables. Tokens/active counters describe this debug process,
not live-course model resource estimates. Unknown failures retain a failure type
and private artifacts; unexpected top-level failures do not falsely promise zero
calls. Repeated debug sessions are distinct and must not be pooled as independent
population samples. Do not edit frozen labels or tune on core/attack cases.

## Next before actual evaluation

Collect actual PDF review/confirmation records and agree live case counts/repeat
quota. Review and explicitly enable a frozen/live executor only afterward, freeze
its committed protocol/build, and run the three-mode comparison with failure/
unknown-usage accounting. Independent grounding grading, safeguards evaluation,
report/PPT/demo and teammate/macOS reproduction remain separate. No new live or
frozen execution authorization is implied by this development checkpoint.


## F-028: consume verified development PDF reviews

```text
uv run python eval/comparison/runner.py dry-run var/evaluation/protocol-DIRECTORY --pdf-review-workspace var/evaluation/pdf-review-DIRECTORY
```

First follow [PDF review steps](PDF_REVIEW_CHECKPOINTS.md). Both artifacts must
bind the same current protocol/build. No rebind, re-extraction, re-confirmation or
reference-invoice substitution occurs. The runner preflights workspace metadata
before dispatching any task. For each selected development PDF, it verifies source,
claim, declarations, draft, product action, audit receipt and authoritative invoice,
opens the original review DB read-only, pins a read transaction and backs it up to
a new comparison intake. It copies bounded verified PDF bytes under the original
server artifact ID and rechecks both the copied DB and persisted PDF bytes before
dispatch. A partially copied
or invalid intake never dispatches a PDF model call. Source review DBs remain
VALIDATED with zero evidence runs; each mode receives its own downstream DB.

The original confirmed invoice, artifact/draft versions and full-PDF security
signals are preserved. One preparation feeds all three modes identically. Private
source_groups.review_checkpoint records source/draft hashes, original versions,
action/request hash and receipt digest/workspace lineage. status.json is only an
export and is never an execution authority. Pending/missing confirmations remain
BLOCKED; invalid checkpoints remain FAILED for every planned mode. All 36 tasks
stay in the report denominator, including partial review sets.

This is still fake-model/replayed development wiring with quality_metrics:false.
Synthetic test confirmations are not human approvals. A future quality executor
must freeze the actual approved review evidence/authoritative inputs with its
execution manifest before dispatch, in addition to protocol/build/source hashes.
Core/attack, live calls, repeated quality trials and crash auto-replay remain
unsupported. No new application API, dependency, migration or auth claim is added.

Protocol verification and PDF checkpoint validation/copy are setup overhead outside
active investigation counters. Human review/extraction is also input preparation,
not active model investigation time. Disclose setup separately in future latency
measurements; these fake wiring runs establish no latency or resource advantage.

F-031 adds a separate [controlled executor](CONTROLLED_EVALUATION.md). This existing
runner remains fake/development-only. Protocol v3 pins both paths; regenerate old
drafts after code changes. No live/held-out workflow was run to implement F-031.

# Controlled execution and v1 exports (F-031)

This closes the controlled-runner/export gap. The existing application/UI still
uses its normal service path. This source-checkout harness is for the preregistered
comparison and never approves coverage or payment. No real model requests have
been made by implementing/testing this feature; tests use mocked HTTP/development
inputs. Model quality, pricing and native macOS behavior remain unverified here.

## Finish the build before the final experiment

Complete remaining analysis and UI/build changes first. Then merge/commit the final
code, regenerate the protocol and collect actual PDF reviews against that build.
Code/source/build changes invalidate old plans and review workspaces. Do not edit
the evaluated checkout during a live run. Preserve recorded builds/inputs/artifacts;
old exports remain analyzable with their pinned manifest, while old executions
must use their original code for export-only recovery. Never rebind/replay them.

## Readiness: read-only, no credentials or dispatch

```text
uv run python eval/comparison/protocol.py prepare
uv run python eval/comparison/controlled.py inspect var/evaluation/protocol-DIRECTORY --selection evaluation
```

Use --selection development for the 12 development cases. Primary evaluation is
30 core plus 15 linked attacks across three modes (135 tasks). Explicitly including
the six predeclared source repeats adds 18 tasks (153 total); it requires quota
approval. Inspect only verifies metadata/review status: no workflow or model calls,
no Settings/.env read. It reports uncommitted code and missing PDF confirmations.

On this Windows host use the existing signed
var/recovery-test-py313/Scripts/python.exe with PYTHONPATH=src if uv's launcher is
blocked. Never weaken Application Control. No dependency was added.

## Freeze actual inputs and scoped allowances

Use docs/PDF_REVIEW_CHECKPOINTS.md to prepare --split all and have humans confirm
actual PDF facts. Reference invoices/labels are never confirmation inputs. Supply
the same-protocol workspace below; a missing confirmation prevents freezing.

```text
uv run python eval/comparison/controlled.py freeze var/evaluation/protocol-DIRECTORY --selection evaluation --pdf-workspace var/evaluation/pdf-review-DIRECTORY --max-model-calls APPROVED_CALL_LIMIT --max-reserved-output-tokens APPROVED_OUTPUT_ALLOWANCE
```

Replace the uppercase placeholders with the actual approved course quota. The
command deliberately provides no arbitrary default spend allowance. Optional
--include-repeats is a separate explicit plan choice. For a small first development
smoke, use --selection development --case-id DEV-001 and explicit approved limits;
held-out evaluation cannot be reduced after seeing predictions.

Freeze requires tracked/committed current code and pinned sources. It creates fresh
private var/evaluation/execution-* storage, verified read-only source snapshots,
source-control byte hashes, authoritative invoice/review bindings, v1 manifest,
plan.json and a private session journal. It makes zero model calls. Actual approved
source_input_hash includes the confirmed intake, PDF receipt hash and trusted
source controls. All tasks are written before dispatch, including planned repeats.

The output prints the plan path/hash, task count and explicit call/output ceilings.
A human must review that concrete plan and approve its exact hash; generating a
hash is not itself approval. Neither the agent nor an old protocol draft supplies
course quota or human review authorization.

## Execute once through the configured course adapter

```text
uv run python eval/comparison/controlled.py execute var/evaluation/execution-DIRECTORY --approved-plan-sha256 HUMAN_APPROVED_PLAN_HASH
```

Only this explicit command reads local Settings/.env. Keys stay local and are never
printed/stored in plans or exported records. Config must match the course-managed
@30875-fall26-openai/gpt-5-nano, low reasoning and the pinned Portkey /v1 gateway.
No live/cached weather is allowed in the controlled comparison. Replayed weather
honors the finite bound fixture key and predeclared TIMEOUT fault; contextual state
resets on errors and is isolated across concurrent callers. Model/source text
cannot change source controls, model route, destinations or budget settings.

The whole session is atomically claimed with its approval hash. A consumed plan
cannot execute again, even with zero calls or after failure. Every outbound model
request reserves its call slot and capped output allowance durably BEFORE I/O.
Only hashes of prompts are journaled, never prompt text or keys. Reservations are
not refunded. Missing/invalid usage or an interrupted request stops all later
network dispatch. Engine attempts and actual network reservations are distinct:
denied engine calls can be counted by its durable budget but make no HTTP request.
The session summary records actual network reservations and reserved output.

These are output reservations, not a guaranteed input-plus-output token/cost cap.
Unknown token totals stay unknown; partial known subtotals stay lower bounds.
Dollar cost remains UNKNOWN until pricing provenance is verified.

Preparation occurs once per source. Exact sealed packets feed independent mode/
repeat databases; frozen source DBs remain untouched. Each mode retains its original
engine budgets and two-operation preparation allocation. Failed preparation marks
that source's tasks FAILED and permits other inputs to continue; allowance/usage
stops keep remaining tasks BLOCKED rather than dropping denominators. All accepted
results finish at the existing AWAITING_REVIEW gate before any human triage action.

## Export and interruption recovery: no replay

Successful execution writes a complete v1 export automatically. Explicit recovery:

```text
uv run python eval/comparison/controlled.py export var/evaluation/execution-DIRECTORY --approved-plan-sha256 HUMAN_APPROVED_PLAN_HASH --acknowledge-interruption
```

Do not use interruption acknowledgement on a healthy running session. It fences
future reservations and late replies, marks pending network usage uncertain and
exports accepted results/failed or interrupted attempts/unstarted tasks. It never
restarts a model/tool call. Existing product recovery remains separate; do not
point the ordinary server at these evaluation databases to bypass session gates.

The first finalized export is stored with its record hash in the private journal.
Repeated export checks/returns that same immutable snapshot; conflicting terminal
revisions are not silently overwritten. Modified result/summary artifacts reject.
Local consistency and an approval hash are not authentication against an owner
who can replace all code/files/journals; no such host-owner guarantee is claimed.

## Continue a closed session (F-035)

`continuation.py` freezes a separate plan from an already exported session. It
retains the full cohort, previously saved outcomes, and any failed or interrupted
tasks. Only tasks that the old journal still marks pending and that have no call
reservations can execute. A fallback saved by the old run stays in the results.

```text
uv run python eval/comparison/continuation.py freeze PARENT_DIRECTORY --approved-plan-sha256 PARENT_HASH
uv run python eval/comparison/continuation.py execute CHILD_DIRECTORY --approved-plan-sha256 NEW_APPROVED_HASH
uv run python eval/comparison/continuation.py export CHILD_DIRECTORY --approved-plan-sha256 NEW_APPROVED_HASH --acknowledge-interruption
```

The new approval binds the parent export, exact task list, and remaining calls and
reserved output tokens. The original reservation for every uncertain call stays
charged, and its actual usage remains unknown. Uncertain usage in the new segment
still stops dispatch. Only one approved child can claim a parent. If needed, a
later segment can continue from the child's new finalized export under another
approval. Keep all ancestors and the original frozen intakes available.

The combined export keeps one record per planned task and copies retained
result, trace and evidence artifacts byte for byte. If execution stopped partway
through a source's modes, the continuation validates and reuses its sealed
initial packet for the rest. An ancestor build may differ in the Python controller
and protocol implementation. The workflow code, source inputs, review receipts,
policy, settings and dependency pins must still match the original checkpoint.

## Output for analysis

- manifest.json: immutable evaluation-results-v1 task plan/provenance.
- task_results.jsonl: one terminal record for EVERY planned task.
- artifacts/TASK/result.json: private typed code-decided InvestigationResult.
- artifacts/TASK/evidence.json: existing masked evidence export when available.
- artifacts/TASK/trace.json: existing sanitized trace when available.
- session_summary.json: counts, network reservations, unknown usage, explicit caps,
  actual once-per-source preparation and timing scope.
- session.sqlite3, intakes/, runs/: private audit/recovery state; never commit/share
  raw DBs or masking material. No new application SQLite migration is introduced.

Missing optional projections have explicit diagnostic codes and cannot establish
zero findings/citations/security failures. Partial failures preserve validated
checkpoint counters/durations with PARTIAL_CHECKPOINT diagnostics. Those durations
are known checkpoints, not promised final investigation durations. setup_ms captures
per-source overhead outside preparation plus per-task DB clone; freeze/global
preflight/export/human waiting are excluded. Shared preparation is already charged
inside engine active_ms, so do not add it again. Wall/human durations remain null
where unmeasured. Analysis must disclose these scopes/status breakdowns.

Use adjudicator.evaluation.results to validate exports. Final quality-shape checks
require the externally pinned manifest SHA and non-development course-live inputs;
validation does not independently prove execution authenticity or model quality.
Metrics, independent human grading and real approved evaluation are still required.
The next implementation target is offline analysis, then UI/build/demo verification;
there is no need to reserve extra implementation just to balance teammate workload.

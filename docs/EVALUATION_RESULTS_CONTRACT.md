# Shared saved-results contract v1 (F-029)

This is the interface between the future controlled executor and Ashutosh's offline
analysis/grading package. It prepares that handoff; it does not implement metrics,
enable live execution, freeze an experiment, or create human judgments.

## Start here

```text
uv run python -m adjudicator.evaluation.results eval/results/examples --require-complete
uv run python -m adjudicator.evaluation.results eval/results/examples --for-quality
```

The first command validates nine synthetic tasks/records. The second intentionally
rejects: fixtures are not final quality evidence. On this Windows host use the
existing allowed var/recovery-test-py313/Scripts/python.exe instead of uv run python
if its launcher is blocked; keep PYTHONPATH=src. No dependency is added.

Import `Manifest`, `PlannedTask`, `ResultRecord`, `validate_records` and
`validate_bundle` from `adjudicator.evaluation.results`. The Python models and
semantic validators are authoritative. `eval/results/manifest.schema.json` and
`result.schema.json` are generated schemas for editors; JSON Schema alone cannot
check paired packets, external plan equality or all cross-field conditions.

## Bundle layout and versioning

| File | Meaning |
| --- | --- |
| manifest.json | evaluation-results-v1 plan/provenance and all planned tasks |
| task_results.jsonl | Terminal records only; one logical final record per task |
| artifacts/TASK/result.json | Private typed saved InvestigationResult for real/fake engine exports |
| artifacts/TASK/evidence.json | Optional existing masked SharedEvidenceExport for independent grading |
| artifacts/TASK/trace.json | Optional existing sanitized trace export |

Actual bundles stay private under ignored var/evaluation; only clearly synthetic
examples/schemas are committed. Contract version is independent of application
SCHEMA_VERSION 2.3.0. Treat v1 as the agreed interface after review; breaking changes
need a new contract version and coordinated exporter/consumer changes.

Artifact paths must be relative under artifacts/, without links, traversal, Windows
streams or absolute paths. Hashes are exact SHA-256 over stored bytes. Validation
checks every supplied artifact with bounded reads. Example artifacts are visibly
synthetic and do not pretend to be real InvestigationResult payloads. Preserve
example bytes on checkout (.gitattributes); regenerate using
`uv run python eval/results/build_examples.py`.

## Manifest and task identity

Manifest contains run_set_id, protocol_hash, 40-hex build_revision, dataset_version,
policy ID/version/hash, configured_model_id, weather_mode, execution_profile and
the full task list. Profiles are SYNTHETIC_FIXTURE, DEVELOPMENT_FAKE or COURSE_LIVE.
Fake runs are development-only with fake-model. COURSE_LIVE must name the existing
course-managed @30875-fall26-openai/gpt-5-nano configuration.

Each planned task carries task_id, source_case_id, split (development/core/attack),
mode (the existing three WorkflowMode values), input_mode, repetition,
parent_case_id, initial_packet_group and source_input_hash. Only attacks have
parents; only core supports additional repetitions. IDs and source/mode/repetition
slots must be unique. Paired tasks must share the same source facts and packet
group. Group identity cannot cross sources. Existing deterministic task IDs should
come from the approved execution plan, never be inferred from record order.

source_input_hash is the hash of the final approved authoritative execution input,
including applicable confirmed invoice/review lineage; it is not a guessed hash of
one visible claim field. The future executor must define/freeze that canonical
input projection in its execution manifest. Protocol preparation currently holds
unconfirmed PDF source rows; that alone is not an authoritative-input freeze.

The executor writes the manifest BEFORE dispatch and never removes failed tasks.
A new run_set_id identifies a distinct execution session. Restarts/retries must
retain planned identity and uncertain reservations; this contract does not permit
automatic replay or pooling multiple sessions into independent observations.

## Terminal record semantics

Records repeat contract_version, run_set_id, protocol_hash, build_revision and the
EXACT planned task. They include status, run_id, packet_hash, prediction, reason_code,
diagnostic_codes, counters, timing, optional artifact references and optional
review_receipt_hash. Free-form raw errors, narratives, secrets, expected outcomes,
label rationales and human overrides are not normalized record fields.

| Status | Prediction and interpretation |
| --- | --- |
| SAVED_RESULT | Required trusted code-decided triage outcome, run ID, packet hash and result artifact |
| FAILED | No valid final result; prediction null; stable reason code required |
| BLOCKED | No dispatch; prediction/run ID null; known zero calls/tools/replans and tokens |
| CANCELLED | No valid final result; keep any known partial counters/timing |
| INVALID_OUTPUT | No valid saved result; prediction null, preserve available usage |
| INTERRUPTED_UNKNOWN | In-flight outcome/usage uncertain; never claim known total tokens |
| NO_RESULT | Explicit missing/lost final result, with reason code and available partial facts |

A saved conservative NEEDS_INFORMATION fallback is still SAVED_RESULT, even with
MODEL_FALLBACK diagnostic; it must not be relabeled FAILED merely because a model
call failed. Non-result statuses map to the analysis NO_RESULT prediction column.
Never use model_proposed_outcome or a later human override as the evaluated outcome.
PDF saved results require review_receipt_hash from the verified review checkpoint.
Paired non-null packet hashes and supplied review-receipt hashes must match
exactly across modes/repetitions. Model instances are revalidated too, so unsafe
model_copy/model_construct usage cannot bypass the public validation boundary.

For non-fixture bundles, validation parses the actual saved InvestigationResult
and checks source/run/mode/packet/prediction plus counters/active time/token total
against the normalized record. This prevents accidental model-proposal substitution
or invented usage. These local consistency checks do not authenticate an exporter.

## Unknown usage and timing

All counters/durations are strict nonnegative integers or explicit null. Floats,
bools, negative values and omitted required fields reject. Unknown is never zero.

| Token state | total_tokens | reported_tokens_lower_bound |
| --- | --- | --- |
| KNOWN | Required complete total | Same value as total |
| PARTIAL | null | Known reported subtotal/lower bound |
| UNKNOWN | null | null |

A known subtotal after an uncertain call is PARTIAL, not the final total. Only the
journal/exporter can establish completeness; do not infer it from a timeout or
sum null values as zero. Model/tool/replan counts can independently be unknown.
There is no dollar-cost field: pricing remains unknown until separately verified.

Timing separates active_ms, setup_ms, human_wait_ms and wall_ms. Active time is
engine investigation time; setup includes protocol/checkpoint/preparation overhead
outside that counter where applicable. Do not add allocated shared-preparation
charges again: existing engine active_ms already includes its per-mode preparation
allocation. Human waiting, UI loading and repeated setup are not investigation
speed. Null timing remains missing with an explicit missing-duration count.

## Missing records, duplicates and quality gates

The validator returns planned/terminal counts, status counts, exact duplicate count
and explicit missing_task_ids. It does not compute outcome metrics. Missing records
make the bundle INCOMPLETE; --require-complete rejects them. Analysis diagnostics
must retain all planned tasks, treating absent terminal predictions as NO_RESULT.
Final exports should explicitly record failed/lost tasks rather than silently omit.
Exact duplicate terminal deliveries are deduplicated. Conflicting versions reject;
never choose the newest or most favorable row. Progress events belong in the
sanitized trace, not task_results.jsonl. run_id is local execution lineage; analysis
joins by run_set_id/task_id, not bare run_id or filenames.

--for-quality requires complete COURSE_LIVE records without development tasks and
an --expected-manifest-sha256 obtained from the separately approved frozen execution
plan. The Python equivalent accepts an independently pinned expected_manifest.
A mismatch rejects. quality_input_structure_valid describes structural eligibility,
not authentic live execution, safety, model accuracy or approval to run. A host
owner could fabricate consistent files/hashes; the trusted exporter, source
verification, approved plan/quota and audit review remain necessary. Core, attacks
and repeats still need separate analysis even within a valid course-live bundle.

## Export mapping for the executor workstream

1. Freeze final build/protocol, task plan and actual approved source/review hashes;
   create manifest.json from that execution plan before any dispatch.
2. Capture only explicit, code-owned terminal state. Map F-028 SAVED_REVIEW to
   SAVED_RESULT when a validated InvestigationResult exists. Map its FAILED/BLOCKED
   records to their corresponding status; do not parse prose to invent outcomes.
3. Copy source_case_id/mode/repetition/group from the frozen task, run_id/packet_hash/
   triage_outcome and counters from the saved result, and PDF review hash from the
   verified checkpoint. Capture explicit error reason codes and journal certainty.
4. Keep canonical saved result artifacts private for local validation. Use existing
   storage.exports.export_evidence and storage.traces.export_trace for masked human
   grading/sharing projections; do not create a new redactor or expose masking keys.
   No real claimant data is approved. Preserve scoped source-packet lineage.
5. Write bounded relative artifact refs and hashes, then run validate_bundle before
   publishing a result bundle to analysis. Do not manufacture known usage or human
   ratings. Evidence/trace refs may be null if unavailable; grading must mark that
   unavailable, not interpret it as zero citations or zero attacks.

The current development runner still exports its own report/tasks files; this
chunk does NOT silently convert them or enable a live runner. The upcoming executor
must implement this mapping explicitly. A complete exporter adapter is separate.

## Analysis ownership and acceptance

See [Ashutosh agent handoff](ASHUTOSH_EVALUATION_HANDOFF.md). Analysis owns metrics,
human-grading templates/import, disagreement records and deterministic tables.
The executor workstream owns actual live dispatch, source/review verification,
frozen input manifests, reservations/recovery and contract-compliant export.
Coordinate interface changes before editing either implementation. Ground truth
stays in the existing grader-only protocol artifact and never enters model inputs.

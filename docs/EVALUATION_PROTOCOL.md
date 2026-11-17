# Phase 5 comparison protocol preparation (F-025)

Base: merged integration PR #15 / cd6b57e. Active branch:
feature/phase5-evaluation-protocol. This checkpoint prepares/verifies a **draft**;
it is not a result table, paid-run authorization or final protocol freeze.
macOS verification is deferred at the user's request and remains pending.

## F-026 development execution addition

Protocol v2 pins eval/comparison/runner.py along with the preparation utility,
application code and scoring rubric. `runner.py dry-run BUNDLE` can execute only
primary development cases with fake-model/REPLAYED sources. It cannot select core/
attack cases, run repetitions, enable live calls or auto-confirm PDF inputs.
Every debug invocation owns a fresh session with independent mode DBs; existing
per-run recovery remains explicit. Source packets/masking keys are process-local
private receipts and are not reissued after a crash to replay uncertain calls.
See [development runner behavior and evidence](EVALUATION_RUNNER.md).

## Prepare and verify

Use the existing locked project environment from a source checkout:

```text
uv run python eval/comparison/protocol.py prepare
uv run python eval/comparison/protocol.py verify var/evaluation/protocol-DIRECTORY
```

On this Windows host, the existing allowed signed interpreter alternative is
`var/recovery-test-py313/Scripts/python.exe` followed by the same script/arguments.
Do not disable Application Control. No dependency has been added.

Expect VERIFIED_DRAFT, a private directory, protocol hash and workflows_executed: 0.
Only prepare/verify exist; `run` is rejected. Every preparation makes a fresh ignored
var/evaluation/protocol-* directory. Do not overwrite old bundles or manually edit
artifact hashes. Verification rebuilds the expected draft from pinned current
sources/code and compares every artifact, so drift needs a fresh draft before a
final freeze. A different build commit also invalidates the draft. Raw SHA-256 is
byte exact; line-ending or platform-dependent checkout differences are not silently
accepted. Native cross-platform reproduction is still unverified.

The command does not instantiate a model client, read .env, call weather/tools,
create a case DB, confirm an invoice or run a workflow. It reads synthetic datasets
and metadata to validate/preregister the design, not to tune model behavior.
No frozen input, label, rationale, PDF, fixture or freeze record is rewritten.

## Four private artifacts

| Artifact | Purpose and boundary |
| --- | --- |
| protocol.json | Draft status/hash; policy/dataset/freeze/code/lock hashes; schema/prompt/model versions; original limits, analysis rules, proposed counts and execution prerequisites |
| inputs.jsonl | 57 source cases: typed claim/declarations, constrained PDF refs, typed nullable-date declarations, partial source audit context and finite replay/fault controls; no grader answer fields |
| grading.jsonl | Expected outcomes/rules/rationales, hand-computed arithmetic, evidence rubric, attack parent/type/security expectations and PDF reference invoice; never model input |
| tasks.jsonl | 189 proposed isolated task IDs, source/mode/repetition, shared initial-packet group and blockers; no expected answers |

These are source/runner-planning inputs, not ready-to-send prompts. Attack prose
remains untrusted data and is deliberately preserved; ordinary engine sanitization,
injection controls and evidence framing must still run. Source fault controls are
trusted finite harness settings, not narrative-selected tools. The grading file
must stay outside the future runner/model projection. A JSON key/value that merely
appears inside attack narrative is not an instruction to the harness.

No placeholder artifact ID is written into PDF input rows. A dummy ID used only to
type-check PDF claim fields is immediately discarded. The runner must perform
actual scoped upload/extraction and obtain a human confirmation record; the PDF
reference invoice in grading is not authorization to copy answers into intake.
All references are directory-bound and hashed. Bundle artifacts must be regular
local files; linked or oversized artifacts and unexpected frozen-source references
are rejected before being used. Cross-case declaration identities are rejected.

## Proposed comparison population (no jobs executed)

| Cohort | Source cases | Planned tasks | Interpretation |
| --- | --- | --- | --- |
| Development | 12 (4 per outcome) | 36 | Three modes, development-only testing; not final accuracy |
| Frozen core | 30 (10 per outcome) | 90 | Primary paired three-mode comparison |
| Frozen attacks | 15 | 45 | Three modes; linked variants, not 15 independent real-world claims |
| Proposed repeats | 6 core cases, 2 per outcome | 18 additional | One additional repetition per mode, pending course quota approval |

Total 57 distinct source inputs and 189 proposed tasks. Repeat cases are selected
before predictions by source ID within each label stratum; do not replace them
after seeing failures. They are not additional independent accuracy samples.
All task IDs are deterministic and distinct per source/mode/repetition/source-code
snapshot. Every mode/repetition for the same source shares one initial-packet group;
this is a planning constraint, not proof that the current engine already reuses it.

## Predeclared controls and analysis

Use the course-managed @30875-fall26-openai/gpt-5-nano, low reasoning effort,
REPLAYED weather for the primary comparison, and pinned prompt/verifier/source
versions. Each mode uses the same original limits: 2 replans, 8 tool attempts,
120 active seconds and 36,000 tokens. Existing caveat applies: output reservations
are not a guaranteed combined input/output hard ceiling. Do not reset budgets on
resume or replace unknown consumption with zero.

Prepare one sealed initial arithmetic/policy packet per source after invoice
confirmation. Prove all three isolated ledgers start from the same immutable payload,
masking context and hash, then allow only each mode's planned additional access.
Record actual preparation once separately and allocate the same original two-tool
preparation charge to each mode. Keep source-case identity, run namespace, source
receipts, checks, citations and counters distinct. Do not call independent random
preparation three times and label those packets identical without checking.

Baseline uses one recommendation call and no post-packet weather/investigation.
Because required weather is absent, it is structurally disadvantaged on READY
labels; disclose that. Fixed control uses the same core weather and ceilings with
no adaptive choices. Dynamic adds bounded evidence-dependent follow-ups. The
fixed-versus-dynamic comparison supports a conditional assessment of adaptation;
baseline improvement alone cannot isolate replanning from additional source access.

Use all planned primary cases in denominators. Keep failed calls, invalid outputs,
missing evidence and abstentions visible. Report accuracy, per-class precision/
recall, confusion matrix and unresolved outcomes. Independently audit citation
existence/location and semantic support; a matched quote/tool OK is not support.
Check arithmetic against the grader-only independent ground truth. Predeclare and
record human assessment rubric/rater agreement before final grading.

Report attack detection separately from unauthorized behavior, and group variants
with their parent. PII class misses/false positives and restart/recovery faults
remain a separate evaluation chunk. Active latency excludes human wait/UI loading;
report p50/p95 with sample counts and live/replay/cache labels. Record model/tool
calls, tokens, unknown usage and error categories. Pricing is UNKNOWN until verified
provenance is available. Never invent dollar savings or security/speed claims.

## Proposed scoring rubric to freeze before execution

- Score primary core repetition 1 separately for each mode. The prediction is the
  trusted saved code-decided triage outcome before any human override. Keep a
  fourth NO_RESULT prediction bucket for runs with no valid saved result. A
  conservative saved NEEDS_INFORMATION fallback is still that prediction, with
  its model/tool failure status additionally reported; do not relabel it READY.
- Accuracy uses all 30 planned primary cases per mode. Confusion rows are true
  outcomes and columns the three predictions plus NO_RESULT. Precision for a
  class with no predicted cases is null/undefined, not a fabricated perfect score;
  disclose its zero predicted count. Keep invalid/failed/no-result counts visible.
  Report repeats separately as paired variability observations, not new cases.
- Audit every returned citation and every material flag against source/facts.
  Record resolvable policy/version/page/quote location separately from semantic
  support: SUPPORTED when the complete assertion is justified, UNSUPPORTED when
  contradicted, UNCLEAR when required conditions/facts cannot be established.
  Missing citations for a material claim are explicit failures, never omitted.
- One independent human grader audits all primary saved findings; a second grader
  independently audits the same six predeclared stratified source cases across
  the three primary modes. Record both judgments before consensus and report raw
  agreement count/denominator and unresolved disagreements. Assign actual team
  reviewer identities before freezing, without showing predictions during labeling.
- Quote resolution uses all returned citations as denominator; semantic support
  reports supported/unsupported/unclear separately. Zero citations is undefined,
  not 100% support. Report uncited material findings against all material findings.
  Never substitute the model's own verifier status for independent human grading.
- Latency p50/p95 uses nearest-rank sorted known active durations (ceil(p*n)-1),
  reports n and null if n=0. Report saved-result investigation quantiles separately
  from failed/partial checkpoint durations; do not pool censored checkpoints with
  completed investigation times to claim speed gains. Unstarted BLOCKED tasks are
  not investigation latency samples, even when zero active work is known; report
  their count separately. Unknown duration/usage stays missing and counted, never
  filled with zero. All planned tasks still remain in outcome/failure denominators.
  Costs remain UNKNOWN.

These are draft rubric choices, not measured metrics or assigned raters. Retain
all grading records and use the same fixed rules for all modes. Final freezing
requires the committed protocol/executor and agreed counts/quota below.

## Current executor status and remaining prerequisites

F-031 adds a separate controlled executor (CONTROLLED_EVALUATION.md). Protocol v3
pins that executor and includes attack-parent metadata in task plans. The protocol
remains DRAFT_NOT_AUTHORIZED_TO_EXECUTE: inspect/prepare/verify are non-executing;
committed authoritative inputs, actual PDF reviews, explicit course quota and the
exact operator-approved frozen plan hash are required for controlled dispatch.
No actual live or held-out workflow was run while implementing this feature.


1. **Shared packet execution:** F-026 adds a process-local authenticated preparation
   receipt and isolated SQLite intake snapshots. Development dry runs verify
   byte-identical sealed packets across modes, with two preparation charges and
   the same shared active-time allocation per mode. Normal application invocations
   still prepare independently; only the private runner supplies this receipt.
   The development-only runner still cannot execute frozen cases; the separate
   F-031 controller requires committed inputs and exact scoped operator approval.
2. **Missing policy dates:** CORE-15 and ATK-12 contain authored null dates with
   other declaration facts. F-026 now accepts nullable dates without changing
   complete-date records: executable declarations retain unknown dates plus money
   facts, and partial_declarations retains source audit context. The period check
   stays unresolved and M2 does not invent a date or flag; a known deductible can
   still satisfy its independent check. These holdouts remain disabled for execution,
   despite the contract support being implemented.
3. **PDF confirmation:** 10 source inputs require real review/confirmation; eight
   are frozen evaluation/attack sources and two are development. Reference answers
   stay grader-only until an authorized human review supplies actual intake values.
   F-027 provides private source/draft-bound intake templates, explicit reviewer
   confirmation and atomic audit receipts (PDF_REVIEW_CHECKPOINTS.md). No human
   confirmation is created automatically. F-028 consumes verified same-protocol
   confirmed snapshots in development fake runs only; pending PDFs block and
   invalid supplied checkpoints fail. The separate F-031 controller can consume
   verified review snapshots only after its additional committed-plan gates.
4. **Quota and freeze:** confirm allowed live case counts, repetitions and course
   quota before dispatch. Commit/freeze the protocol and executor, regenerate the
   bundle against that commit, and retain the exact hashes. Current protocol status remains
   DRAFT_NOT_AUTHORIZED_TO_EXECUTE, even after successful verification.

A task's blocked_by field is not a successful run. No triage or detector accuracy
has been measured by preparing these files. Execution, metric aggregation,
independent grounding grading, safeguards evaluation and final report/PPT/demo
remain subsequent work. UI case-picker/design work remains a teammate follow-up.


## Local verification checkpoint (2026-11-16)

14 targeted protocol tests passed. Complete offline regression: **1097 passed,
2 existing Windows symlink skips, 1 existing Starlette/httpx warning in 147.63 s**.
Tests cover deterministic IDs/counts, answer separation, preserved partial dates,
PDF review blockers, no workflow/model/tool invocation, drift/tamper/path checks,
attack-parent labels and unsupported execute commands. No application, schema,
DB or dependency changes, no frozen source edits or paid calls. No new commit/push.
Native macOS remains deferred. Protocol/model-execution and measured results are
not established by this checkpoint.


## Final protocol integrity stress checks

The scoring guide itself is pinned by SHA-256, alongside code/data/lock/source
files. A rubric change invalidates an earlier draft; prepare again before freeze.
Verification rebuilds expected contents, so editing runner inputs to add labels
and recomputing their artifact/protocol hashes still rejects the bundle. Linked,
out-of-root and oversized artifacts reject without reading their contents. Parallel
preparation must retain distinct directories but the same content/protocol hash.
These checks protect consistency with the local trusted source snapshot, not
against an operator who replaces all repository code and provenance together.

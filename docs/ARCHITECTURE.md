# Architecture map

The shape of the system, not implementation detail. Full design: `Adjudicator_System_Design_Architecture.html`; requirements: `SRS.md`; build order: `PLAN.md`. Call-level detail: `docs/FLOW.md`.

## Purpose

Local prototype that triages wind-related roof-damage claims into READY_FOR_REVIEW, NEEDS_INFORMATION or FLAGGED_FOR_INVESTIGATION, with every finding tied to evidence. A human decides; the system recommends. Three workflow modes are compared on the same frozen cases.

## Modules (`src/adjudicator/`)

| Module | Responsibility | Status |
| --- | --- | --- |
| `contracts/` | Versioned Pydantic schemas and enums shared by everything | Done |
| `settings.py` | Environment config (`.env`), secret handling | Done |
| `ingestion/` | PDF upload boundary, extraction draft, confirmation state machine | Done |
| `storage/db.py` | SQLite connection and transactions | Done (Phase 3 extends) |
| `tools/arithmetic.py` | Deterministic invoice checks (Decimal, cents) | Done |
| `tools/weather.py` | Open-Meteo adapter with LIVE/CACHED/REPLAYED provenance | Done |
| `llm/client.py` | Course model client (sends `reasoning_effort`) + fake client for tests | Done |
| `workflows/baseline.py` | Evidence packet, recommendation prompt, citation binding, outcome precedence (M1/M2), mode entry point | Done (Phase 1–2I) |
| `retrieval/policy.py` | Hash-checked, page-aware fixed-policy extraction and bounded keyword search | Done (2A) |
| `retrieval/questions.py` | Fixed-topic questions prioritized from synthetic sanitized claim facts, bounded excerpts and explicit gaps | Done (2C) |
| `storage/checks.py` | Persistent required checks, immutable revisions, attempt replay, supersession and completion rules | Done (2C, 2I) |
| `storage/ledger.py` | Immutable case/run-scoped source evidence, sealed packet lineage, separately saved results | Done (2B), with assessment guards (2D) |
| `verification/policy.py` | Actual-source citation locations and optional bounded semantic assessment | Done (2D); model judgments remain fallible |
| `verification/service.py`, `storage/assessments.py` | Persist scoped assessment audits; remove unverified policy conclusions from final results | Done (2D) |
| `security/evidence.py`, `storage/exports.py` | Versioned bounded model views, exact quote resolution, scoped shared export; private sources preserved | Done (2E, 2I); synthetic only |
| `workflows/states.py` | Explicit trusted transition allowlist reused by intake and investigation | Done (2F) |
| `workflows/investigation.py` | Confirmed-input mode service, atomic persisted review gate and explicit human review | Done (2F/2G); human-review resumption remains later |
| `workflows/engine.py` | Shared three modes, core weather (one retry) and finite evidence-dependent retrieval/clarification rules | Done (2G, 2H, 2J) |
| `storage/decisions.py` | Immutable scoped action/gap records, separate from factual evidence | Done (2G) |
| `workflows/budget.py` | One run allowance: tool/replan/model reservations, shrinking deadlines, unknown-usage stop | Phase 2H |
| `verification/service.py` | Registry-driven outcome gate, M1 rule finding | Phase 2I |
| `investigation.cancel_case` | User cancellation that late work cannot overrule | Phase 2J |
| `intake.load_declarations` + `ev_decl` | Declarations saved at submission; code checks for period/deductible and M2 | Phase 2I |
| `verification/service._complete_semantic_checks` | Citation checker completes coverage/exclusions; M3 | Phase 2I |
| sanitizer, recovery, tracing (planned) | Full PII detection, resumable state, observability | Phase 3 |
| UI + eval harness (planned) | Application boundary, review screens, comparative evaluation | Phase 4–5 |

## Data movement

```mermaid
flowchart LR
    U[Claim input: structured or PDF] --> I[ingestion: validate / upload / confirm]
    I --> DB[(SQLite: cases, artifacts, confirmed invoices, actions)]
    DB --> P[build_packet: sealed EvidencePacket]
    A[tools/arithmetic] --> P
    R[fixed-policy extraction and keyword retrieval] --> P
    P --> L[(SQLite: run-scoped evidence ledger)]
    L --> C[Initialize required-check registry]
    C --> M{run_mode}
    M --> B[ONE_PASS_BASELINE: 1 model call]
    M --> FS[FIXED_SEQUENCE_CONTROL: weather + checker]
    M --> DA[DYNAMIC_ADAPTIVE_WORKFLOW: weather + follow-ups + checker]
    W[tools/weather] --> FS
    W --> DA
    B --> V[Citation binding and location audit]
    FS --> V
    DA --> V
    V --> K[Citation checker: coverage/exclusion only, fixed/dynamic]
    K --> O[decide_outcome in trusted code: M1, M2, M3 + required checks]
    O --> RES[InvestigationResult: SQLite + var/runs/]
```

## Trust boundaries

1. Claim narratives, invoice text and PDF text are **untrusted**: wrapped in `<evidence>` tags, never turned into instructions or tool arguments.
2. The model only proposes; `decide_outcome` applies approved rules.
3. A PDF invoice becomes authoritative only through human confirmation (`investigation_inputs`).
4. Secrets live only in `.env` and `SecretStr`; never in prompts, traces or exports.
5. Ledger and required-check reads require case and run IDs. Preparation evidence is copied into each run; its sealed packet stays unchanged. Saved model findings are separate from source/tool evidence. ID resolution proves scope/existence, not semantic support.
6. Required-check history is append-only. Updates require the expected current revision; historical replay never changes the latest state. Retrieval text cannot mark a policy check SATISFIED; a supported narrow assertion also does not complete the whole check.
7. Model citation proposals supply only evidence ID and quote. Application code reconstructs metadata and verifies location against the actual index and run ledger. Interpretation audits are separate from factual evidence; claimed verification requires a matching saved assessment. The baseline has no extra semantic call and retains UNKNOWN support as unresolved.

## Data assets

`data/policies/` (fixed policy), `configs/policy_manifest.json` (its hash and key pages), `data/weather_fixtures/` (recorded responses for replay), `data/cases/` (labeled sets + `FREEZE.json`), `var/` (private runtime: db, uploads, runs, cache; gitignored).

## Evidence privacy boundary (Phase 2E)

Separate `EvidenceMaskingMetadata` and `SharedEvidenceExport` contracts preserve existing packet/result serialization. Private reconstruction metadata lives only in the sealed preparation audit; model/export projections omit it. Canonical ledger records and quotes remain original. Outbound baseline and optional verifier evidence use stable per-packet placeholders. Unique masked quote spans resolve back to the cited original before location checks; ambiguous/fabricated tokens fail closed. Legacy packets still load and verify seals but need fresh preparation before dispatch/export. Bounded configured identifiers and contact patterns do not provide production privacy guarantees; full Phase 3 detection remains required.

## Execution lifecycle (Phase 2F)

The existing `cases.state_json` is authoritative; no competing execution table or new contract fields were added. `workflows.states.transition` validates a fresh state against the eight-state allowlist. Intake creates RECEIVED inside its submission transaction, then VALIDATED or AWAITING_INPUT_CONFIRMATION. Amendments clear obsolete active run snapshots while retaining invoice/review history and immutable ledger records.

The callable investigation service takes a case/run and expected case version, resolves confirmed input, prepares a packet, then claims INVESTIGATING with optimistic version checks. External calls never hold a database transaction. The trusted result is saved with AWAITING_REVIEW in one transaction only while the same run/version still owns the case. Human `review_case` actions alone complete/override or request follow-up, using the existing idempotent actions store. The old recommendation remains immutable. Request-more-evidence records the transition/question; adaptive execution and durable worker recovery remain later work.

## Shared modes and decisions (Phase 2G)

The original sealed preparation packet is common lineage for every mode, never expanded or resealed. The engine leaves baseline sealed-only. Fixed/dynamic append weather to their isolated ledger; dynamic inspects actual missing source questions and arithmetic/weather gaps, then makes one finite trusted rule pass. New policy context uses the same indexed policy/version/declared source hash and cumulative excerpt allowance. The recommender receives an independent scoped evidence/question view, restoring citations against those sources while retaining the original packet hash. Core weather arguments come only from trusted structured intake, not document/model prose.

WorkflowDecision is a separate additive contract/table. Gap/action records are application interpretation, not factual evidence; scope/replay/evidence bindings validate on save and reload. Shared export adds masked decisions; CaseState.plan keeps readable action summaries. Model judgments never grant permissions, and retrieval never satisfies a semantic policy check. Direct engine callers must supply trusted ClaimInput since exact coordinates intentionally are not sealed into the model packet; the service supplies saved intake. Human-review resumption, budgets, full outcome enforcement and crash recovery remain later work.
## Live model calibration and policy rules (Phase 2I live passes)
Nine live passes on the 12 dev cases (`scripts/token_fit.py`, results in F-013) changed these settings and rules. Each row names the decision with the full reasoning.

| Area | Current design | Why | Decision |
| --- | --- | --- | --- |
| Declarations | Saved as a separate record at submission (`--declarations`); evidence `ev_decl` in every mode | Policy form has no declarations page | D-038 |
| Code policy checks | Period (inclusive) and deductible complete in code; M2 in code | Facts come from declarations, not judgment | D-038, D-039 |
| Citation checker | Runs in fixed/dynamic only, on the shared budget; baseline stays one call | SRS FR16 fixes baseline at one call | D-038 |
| Checker scope | Only COVERAGE / EXCLUSION / NO_EXCLUSION findings; others get a location-only audit and are removed | Other findings complete no check | D-042 |
| Checker prompt (`policy-support-v6`) | Judges only its assertion; HO-3 Coverage A is open perils; wind is not excluded; B.1 needs a Section A cause | Checker answered UNKNOWN or misread B.1 | D-042, D-044, D-047 |
| Exclusion assertions | Checker judges a fixed sentence built from the category, not the model summary | Misfiled summaries produced false M3 flags | D-046 |
| Exclusion findings | Prompt asks for three, one per clause; only supported NO_EXCLUSION findings citing every retrieved section complete C4 | One finding judged against three clauses failed | D-044 |
| M3 rule | Needs checker support **and** an excluded-cause term in the narrative | Checker alone produced false flags | D-047 |
| Citation binding | Bound citations join `evidence_ids`; quotes ignore PDF line-break hyphens and copied JSON escapes; a quote is rebound only to the single run excerpt containing it | Most model quotes failed exact matching | D-041, D-045, D-046 |
| Model output cap | 8,000 tokens for recommendation and checker | 4,000 was spent entirely on hidden reasoning | D-040 |
| Reasoning effort | `COURSE_LLM_REASONING_EFFORT=low` | Default effort returned no answer in about half the calls | D-043 |
| Token budget | `MAX_TOKENS=36000` | Measured runs use 12–21k tokens | D-041 |
| Escalation stop | Not built | Undefined in PLAN, absent from SRS | D-048 |

Historical live-tested prompt versions: `baseline-v8` / `policy-support-v6`. F-015 now uses `baseline-v9-framed-evidence` / `policy-support-v7-framed-evidence`; system instructions are unchanged but framing/correction changed. Remeasure live dev quality before freezing the integrated build for Phase 5.


## Local Phase 3 PII work awaiting review

F-014 extends the existing projection boundary with `security/pii.py` and masking version `evidence-view-v2-context-pii`. Contextual identities discovered during preparation remain private; outbound recommendation/verifier packets and shared exports use the same fail-closed projection while canonical evidence remains intact. This is bounded basic detection, not full named-entity recognition: synthetic-only inputs remain required. Durable recovery, injection controls and complete tracing are not implemented by this work. Details: `docs/PII.md`.


## Phase 3 injection boundaries (F-015, local checkpoint)

`security/injection.py` screens bounded private source views and emits sanitized versioned codes, never raw excerpts. PDF extraction audits full text, including text not parsed as invoice fields; its signals are sealed into preparation and persist after confirmation. The mode engine, post-weather path, recommender and semantic assessor screen their actual context. Flagged evidence is quarantined from affected model dispatch and goes through the existing atomic human review gate with SECURITY_REVIEW_REQUIRED and independent security_signals. Detector misses cannot grant permissions: engine tools have explicit finite mode allowlists, trusted structured arguments and fixed destinations; reply schemas and case version transitions remain authoritative. Escaped JSON source framing is not a sandbox. Additive draft signals keep existing saved drafts readable, but old PDF drafts need re-extraction before dispatch. No dependencies or DB migration. Source canonical records remain unchanged. Detailed limits and offline development measurements: `docs/INJECTION_DEFENSES.md`.

## Injection stress follow-up (D-054)

The F-015 checkpoint now also hardens model streaming/content/metadata, explicit
model/weather redirect denial, malformed/cache weather validation and source-error
sanitization. Screening covers aggregate field/page context under normalized-text
limits. Initial 21 failing probes now pass; full offline suite is 791 passed with
two privilege skips. The 300 correlated mutation examples retain 66 encoded misses;
permission controls are evaluated separately with detection disabled. These local
results do not validate live model semantic robustness or provide a PDF/process
sandbox. See docs/INJECTION_DEFENSES.md and the F-015 work record.

## Durable execution foundation (F-016, local verified checkpoint)

New `storage/execution.py` provides versioned private execution/call/event tables, ownership context and guarded reads; `workflows/durable.py` adds persisted budget/call boundaries and leases; `workflows/recovery.py` supplies explicit idempotent expired/failed recovery. SQLite migrates legacy v0 to additive v1 under FULL/WAL transactions; public storage composition uses savepoints. Four contract fixtures document independent execution-state versions. Current case/run/invoice/packet binding, owner/fence and lease expiry are checked inside every managed write; model/tool reservations precede I/O and completion receipts link exact attempts/evidence.

Recovery preserves original limits, known usage and conservative unknown reservations/time, then returns to saved human review without repeating work. A validated candidate survives a crash before the final review commit; completed private model replies/audits remain available even before candidate creation. Binding does not advance heartbeat without charging time; failure and cancellation account their last active interval. No automatic same-step replay or controlled human continuation is claimed. Legacy runs without original budget records stay readable but cannot invent recovery allowances. Source/cache I/O and pure preparation have the explicit boundaries in docs/RECOVERY.md.

Final offline check: 854 passed, two Windows privilege skips, no warnings; 59 recovery probes include real process exits, repeated races, corruption, every-writer stale callbacks and accounting seams. Signed Python 3.13.7 used the same exact lockfile versions after Windows blocked the original unsigned launcher; no policy/dependency changes. Native macOS/live endpoint quality remain pending. The broader exportable tracing and executed more-evidence workflow follow next.

## Human review continuation (F-017 local)

SQLite v2 adds `continuation_requests`, managed by storage/continuations.py.
workflows/resume.py claims a linked child with immutable parent evidence/results
and inherited call receipts marked origin_run_id. The same global budget and
execution fences protect all new work; human waiting is excluded and unknown usage
blocks dispatch. Only approved structured checks select fixed source operations.
Human context stays unverified, cannot amend invoice/declarations and must pass
PII/injection boundaries. Semantic audits bind the current supplemental facts;
prior semantic proofs remain in the parent. Shared child exports distinguish
cumulative counters from run-local deltas. No automatic worker or benchmark-mode
change is introduced. See REVIEW_RESUME.md; comprehensive traces follow next.


D-059 adds an original private input digest to the additive ExecutionRecord contract.
Exact location/time omitted from the model packet therefore still have an execution
binding. It never enters shared exports. Continuation checks independently reconcile
source, original result/mode and completed receipt accounting; an old execution
without the digest cannot authorize new external work. These consistency checks
are not a MAC or protection against an attacker rewriting all database records.


## Sanitized tracing (F-018 local)

SQLite v3 adds append-only application trace rows and per-run head records. Typed
TraceEvent/SharedTraceExport contracts restrict payloads to enums, numeric metrics
and keyed opaque references; raw prompts, replies, arguments and human prose have
no field. The original private case/run columns route records; they are not shared.
Lifecycle/call/check/decision/support/review writes and trace appends share their
transactions, including recovery and cancellation. Head-anchored keyed chaining
detects independent event deletion/mutation; it does not authenticate a hostile DB.
Exports are bounded consistent read snapshots, check counters against receipts and
terminal events, distinguish inherited vs local calls and native vs partial legacy
coverage, and preserve unknown time/usage/pricing. See docs/TRACING.md for limits.


D-062 adds an original execution trace marker and signed initial limits. Native
history loss cannot silently become legacy coverage; genuine old executions remain
partial. Writers authenticate first/tail rows and head, while export validates the
full chain and reconciles lifecycle, limits, pending reservations and counters.
Native export contracts require an original start/limits/current counters. See
TRACING.md for the two explicitly unexecuted Windows file-symlink fixture checks.


## Phase 4 local HTTP boundary (F-020)

`api/app.py` adapts typed HTTP requests to existing intake/workflow/export services;
`api/boundary.py` enforces loopback/origin/request byte/capacity limits and fixed
private-error handling; `api/runtime.py` owns lifespan, OS DB exclusion and one
background worker. `contracts/api.py` defines API/job envelopes; `storage/api_jobs.py`
stores canonical receipts in additive SQLite v4, independent of the workflow call
journal. No model calls run in request handlers, no raw file route is mounted and
no UI is included yet. Queue/recovery/fence semantics and startup commands are in
`docs/API.md`; the service/CLI layers remain callable without HTTP.


## Phase 4 intake screen (F-021)

`ui/routes.py` serves four literal packaged resources through the existing local
FastAPI app; `ui/index.html`/`styles.css` provide responsive intake and saved-state
views; `ui/intake.mjs` builds/validates exact-string payloads and retry identities;
`ui/app.mjs` coordinates form state, safe DOM rendering, uploads, explicit PDF
confirmation and saved-case loads. API CaseDetail adds optional scoped artifact
metadata without raw files/paths or a DB migration. No frontend package dependency,
external asset, browser persistent claim store or implicit model call. See
`docs/INTAKE_UI.md` for startup, privacy limits and browser/fault-test evidence.


## Phase 4 progress screen (F-022)

`ui/progress-state.mjs` owns scoped read lifecycle, job discovery, run selection,
poll bounds, stale-response fences and explicit original-request mutation retries.
`ui/progress-view.mjs` projects saved state/checks/accounting/recommendation/sources
using text nodes. `ui/app.mjs` coordinates intake/view/bookmark navigation and
protects dirty forms/uncertain mutations. Two added literal module routes retain
the existing local CSP boundary. GET case jobs is paginated with independent
active receipt, receipt mode is optional and execution status adds saved stop
reason; no new DB schema or dependency. Existing masked evidence/code-only trace
services remain the sharing boundary. Details and limits: PROGRESS_UI.md.


## Phase 4 human-action screen (F-023)

`ui/review-state.mjs` defines pure client gates/builders for typed finite human
review/continuation/recovery; backend services retain final authority. Packaged
`review-view.mjs` owns memory-only drafts, inspect/confirm dialogs, recorded review
history, lineage and explicit resume/recovery controls. ProgressSession reuses its
mutation fence and original-request retry for all actions; refresh additionally
loads scoped continuation lineage without dispatch. App guards dirty review drafts
alongside intake state. No schema migration, new API or dependency. See REVIEW_UI.md.


## F-024 local release readiness

`scripts/check_local_release.py` is a source-checkout QA runner (standard library),
separate from the packaged application and evaluation harness. It launches the real
CLI/server with fresh private test storage and explicit offline settings, inspects
HTTP contracts/restart lineage/failure behavior and retains ignored finite reports
plus a code-only sample trace. Tests verify inherited operator/live settings cannot
redirect it, and failed assertions stop its own server. No dependency/API/DB change.
Operating and independent-platform acceptance: docs/RELEASE_READINESS.md.

F-024 gate hardening: a QA-only child hook runs the unchanged CLI and records a
fresh per-start readiness nonce after Uvicorn binds. Parent HTTP waits for that
receipt, preventing a foreign server on a collided port from masquerading as its
child. Proxy-free/no-redirect HTTP keeps probes on loopback. No new app routes.


## F-025 comparison preparation boundary

`eval/comparison/protocol.py` is a source-checkout planning/validation utility.
It separates typed runner source inputs from grader-only expected answers and
writes deterministic draft metadata/task plans under ignored private var/ storage.
Hashes bind actual source/code/lock bytes and artifact contents; verification
rebuilds the expected draft, not merely trusting submitted hashes. No new app API,
contract/DB migration, model client, source adapter call or executor is introduced.
Authored partial dates are preserved as blocked planning inputs, pending proper
contract support. Actual shared sealed packet reuse remains the next harness task.

## F-026 shared preparation boundary

workflows/preparation.py owns immutable process-local prepared packet receipts,
full confirmed-input/policy binding, authenticated integrity and allocated prep time.
workflows/investigation.py optionally consumes a validated receipt internally; each
mode retains its own mutable SQLite state, durable budgets and recovery protocol.
eval/comparison/runner.py is a source-checkout development-only fake client harness,
not a production/live evaluator. Protocol v2 preserves nullable policy dates and
pins runner code plus scoring guide. HTTP exposes no receipt parameter. SQLite
schema remains v4; partial policy dates extend accepted contract inputs, while
missing period facts remain unresolved through rule and registry enforcement.

## F-027 PDF review boundary

eval/comparison/pdf_review.py owns source-checkout review orchestration and typed
ReviewSubmission envelopes. It reuses bounded product upload/intake/confirmation,
with one private SQLite DB per PDF and an evaluation-only audit table in those new
DBs. Product schema v4, contracts and HTTP remain unchanged. Protocol code hashes
now include the review helper. No model, workflow, grader-invoice or live executor
capability is added. Actual human review is pending; runner consumption is separate.

## F-028 reviewed PDF runner integration

runner.py optionally accepts a PDF review workspace; pdf_review.py exposes private
same-protocol verification and development-only copy_confirmed_intake. A read-only
source transaction backs up confirmed intake and its audit to fresh comparison
storage; bounded verified PDF bytes and original artifact/draft/invoice lineage
travel with it. Recheck the copy before shared preparation. Per-source report
metadata preserves receipt/request/source hashes; status exports supply no authority.
No app API, dependency/schema migration, live or frozen workflow is added.

## F-029 offline saved-results interface

adjudicator/evaluation/results.py defines the independent evaluation-results-v1
manifest/task/final-record interface and standalone validator. It has no model or
workflow dispatch. Generated schemas and clearly synthetic fixtures live in
eval/results/. The future executor exports this contract; eval/analysis/ will consume
it and separate grader truth/human judgments. Model/file/cross-task checks retain
missing/failure/unknown states and reject unsafe artifacts. App SCHEMA_VERSION and
SQLite are unchanged; new source modules are automatically pinned by protocol code
hashing. See EVALUATION_RESULTS_CONTRACT.md and ASHUTOSH_EVALUATION_HANDOFF.md.

## F-031 controlled executor and export

eval/comparison/controlled.py orchestrates inspect/freeze/execute/export. It reuses
existing typed intake/shared preparation/three-mode engine and exports F-029 v1.
adjudicator/evaluation/session.py owns a separate private session journal for
one-shot approval, task transitions, pre-I/O model reservations, usage stops and
fencing. App SQLite v4 and normal UI/service paths are unchanged. Weather replay
context is finite and context-local. PDF source copies remain read-only with bound
human receipts. Controlled plans independently resolve draft protocol prerequisites;
protocol preparation alone never authorizes a run. CONTROLLED_EVALUATION.md defines
commands, output/recovery, timing scopes and remaining real-evaluation prerequisites.

## F-030 offline analysis

eval/analysis/analyze.py sits after the F-031 export. It reads only validated v1
bundles (adjudicator.evaluation.results) and the protocol's grading.jsonl, and writes
metrics/tables plus CSV grading sheets. It has no model, tool, DB or workflow access.
See EVALUATION_ANALYSIS.md.

## F-032 development-case picker

api/dev_cases.py reads data/cases/dev_cases.json once at app creation and serves an
allowlisted claim/declaration projection plus each PDF case's own invoice bytes.
It is a form prefill source only; all saves use the existing intake services.

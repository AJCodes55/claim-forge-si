# Adjudicator Implementation Plan

Project 2 | Version 2.3 | November 10, 2026 | Team review

This plan incorporates the Adjudicator v2.1 HTML architecture and resolves its review findings in five engineering phases for a local wind-related homeowner roof-damage triage prototype. Each phase specifies implementation tasks, interfaces, failure behavior, and evidence required for completion. Responsibilities remain unassigned until the team reviews the plan. A later 2/2/1 allocation is possible, but phase count alone does not represent equal effort.

## Implementation authority and reading order

This is a build plan, not a claim that any application code, policy corpus, API validation or evaluation dataset already exists. Phase ownership and presentation/report/demo assignments remain open. A later 2/2/1 allocation is a team decision, with dependencies and effort considered.

Read the architecture decisions and three-mode protocol first, then implement Phases 1–5. The SRS in [SRS.md](SRS.md), including the added FR14–FR18 / SEC05 requirements, defines acceptance. Where the HTML examples disagree with PLAN.md or SRS.md, follow PLAN.md and SRS.md. Do not copy its sample validators, client-controlled PDF paths or run loop unchanged.

Core changes carried into implementation:

- Evidence must support the actual finding; an existing evidence ID, successful tool response or real quote is insufficient.
- Required-check status is tracked explicitly and updated after recovery. Historical failed attempts remain in the audit history without permanently poisoning a resolved check.
- All three experimental modes begin with the same sealed arithmetic/policy packet and use isolated run state.
- Uploaded PDFs use server-managed artifact IDs and confirmed invoice versions. Forty characters is a low-text heuristic, not a scanner classifier.
- Prompt delimiters are formatting. Permissions, validated arguments and trusted state transitions enforce action boundaries.
- Human actions are atomic and idempotent; restart recovery preserves budgets and rejects stale workers.
- Weather capability, policy suitability and model limits must be validated rather than assumed from placeholder names.

Do not hardcode a weather resolution or model provenance description merely because it appears in the HTML. Record the selected source/model and validated metadata for the actual query. Open-Meteo remains the first candidate, not an already verified source.

The one-pass baseline makes one recommendation call. If shared semantic-verification calls are required, run the same validation policy across all modes, record those calls separately, and do not claim that total model usage is one call. Verification may mark a finding unresolved; it must not perform adaptive evidence gathering for the baseline.

## Build sequence at a glance

| Step | Work package | Dependency | Runnable checkpoint |
| --- | --- | --- | --- |
| 1 | Repository, typed settings, schema version and contract fixtures | Confirmed scope | Settings and contracts validate without live credentials in tests. |
| 2 | Policy/weather validation and case manifest | Authorized sources | Validation report records actual source behavior and open gaps. |
| 3 | Server-managed upload, extraction draft and confirmation | Artifact/case contracts | Investigation rejects an unconfirmed or changed draft. |
| 4 | Decimal arithmetic, weather adapter and model client | Contracts and source decisions | Independent fixtures and controlled error cases pass. |
| 5 | Fixed policy indexing, sealed preparation packet and baseline | Confirmed invoice and source versions | Same packet hash is used in independent benchmark runs. |
| 6 | Required-check registry and citation/finding validator | Evidence ledger | Unsupported findings and omitted checks cannot produce ready status. |
| 7 | Fixed-sequence control | Common packet and weather tool | Predefined checks run without evidence-dependent follow-ups. |
| 8 | Bounded dynamic investigation | Same tools and validation | Missing evidence triggers a logged, permitted follow-up within limits. |
| 9 | PII and injection controls at every boundary | Contracts; start before any live model work | Known raw identifiers are absent from captured outbound packets and exports. |
| 10 | Durable reservations, review, lease fencing and recovery | Persistent case/run model | Restart, duplicate action, crash and stale-worker tests pass. |
| 11 | API and UI integration | Stable examples; real review service for functional controls | Claim → confirmed invoice → investigation → saved review → resume works. |
| 12 | Three-mode evaluation and final artifacts | Frozen code/data/protocol | Results regenerate from saved outputs and link to evidence. |

The table is a dependency map, not a requirement to postpone security or storage. Design run isolation, sanitization, versioning and transactions in Phase 1. Implement a minimal persistent path early, then complete the Phase 3 fault and security gates before release.

## Configuration contract to implement

Create `.env.example` without real credentials. The following is the target configuration contract; these files and commands are deliverables to build, not existing application features.

```dotenv
COURSE_LLM_BASE_URL=
COURSE_LLM_API_KEY=
COURSE_LLM_MODEL=
SQLITE_PATH=var/adjudicator.sqlite3
UPLOAD_ROOT=var/uploads
POLICY_MANIFEST_PATH=configs/policy_manifest.json
WEATHER_MODE=LIVE
MAX_REPLANS=2
MAX_TOOL_ATTEMPTS=8
MAX_ACTIVE_SECONDS=120
MAX_TOKENS=36000
UPLOAD_MAX_MB=10
```

- Define the upload limit exactly as `10 * 1024 * 1024` bytes, document it as 10 MiB, and enforce it while streaming before storing excess data. The HTML's “10 MB” is normalized to this explicit implementation limit.
- `WEATHER_MODE=LIVE` means request the validated live source; `CACHED` means use an explicitly enabled cache policy with original provenance; `REPLAYED` means deterministic fixtures, visibly labeled. The exact miss/refresh behavior must be documented and tested. Never silently change an evaluation run's source mode.
- Select one HO-3 PDF at `data/policies/ho3_sample_policy_v1.pdf`. The manifest must include internal policy ID/version, file hash, original form identity, origin, permission basis, page count, effective scope and validation notes. `HO3_TX_WIND_V1` / `2026.1` are internal defaults, not proof of a selected Texas policy.
- Missing required live configuration fails live startup with a sanitized error. Offline tests use an explicit test profile and fake model/fixtures. No secret or raw upload enters version control.
- Budgets are prototype defaults. Test enforcement against the actual course endpoint. When token accounting cannot establish a hard ceiling, retain conservative reservations and disclose the uncertainty.

### System objective

Accept a claim and invoice, retrieve relevant policy evidence, check invoice arithmetic, obtain weather context, conduct bounded follow-up investigation, and present a recommendation for human review. Save and resume the case safely. Use the course-managed model and report measured results instead of promising speed, accuracy, or security guarantees.

| Phase | Finished work package | Dependencies |
| --- | --- | --- |
| 1 Foundation and baseline | Validated sources, contracts, labeled cases, deterministic tools, model adapter, baseline. | Agreed scope and authorized data/model access. |
| 2 Retrieval and investigation | Cited policy retrieval, evidence ledger, bounded adaptive investigation, validated findings. | Phase 1 contracts and tools. |
| 3 Safeguards and durable review | PII handling, injection defenses, persistent review/resume, recovery, sanitized traces. | Phase 2 workflow; security interfaces start earlier. |
| 4 UI and integration | Working claim-to-review interface, stable application boundary, integrated failure handling. | Sample contracts from Phase 1; real workflow from Phases 2 and 3. |
| 5 Evaluation and delivery | Frozen comparisons, security/recovery tests, analyzed results, demo, presentation, report. | Complete integrated path; evaluation design starts in Phase 1. |

### Scope boundaries

Retain policy citations, deterministic arithmetic, weather context, replanning, saved review/resume, PII redaction and injection defenses. Defer six-agent deployment, model routing, production hosting, OCR, payouts, fraud probability claims, and optional pricing benchmarks without validated provenance.

### How to use the plan

Build one vertical path early, then meet the detailed gates before calling a feature complete. UI mockups and evaluation scaffolding can proceed against versioned examples. No partially protected workflow should process real personal data or be presented as release-ready. The SRS and architecture-specific additions in [SRS.md](SRS.md) define acceptance requirements. This plan governs where the HTML example code differs; the HTML remains a reference and is not executable application code.

## Architecture decisions and resolved gaps

Implementation baseline: one local Python application with FastAPI, a small browser UI, SQLite persistence, page-preserving policy retrieval and one course-managed model adapter. Keep module boundaries explicit without deploying separate agents or services. The following decisions replace ambiguous or unsafe HTML examples.

| Issue in the HTML | Implementation decision | Proof required |
| --- | --- | --- |
| Evidence ID or page existence treated as support | Bind ledger, run, document, chunk and excerpt; track semantic support and required-check completion. | Unrelated evidence, unsupported quote and absent-check tests. |
| Baseline table and pseudocode differ | Use a sealed common arithmetic/policy packet; no baseline follow-up tools. | Packet hashes match; run call logs show mode-specific behavior. |
| Shared case ledger across modes | Separate case/run namespaces linked by source_case_id; no inherited results. | Run order does not change a mode's available evidence. |
| Client-supplied PDF path | Server-generated artifact ID, private root and computed hash. | Traversal, wrong-case and forged-hash rejection. |
| 40 characters treated as scan detection | Treat as configurable low-text signal; assess every relevant page and extraction quality. | Short valid and mixed-page PDF fixtures. |
| Tags called a security sandbox | Tags are formatting; tool permissions and trusted state logic enforce boundaries. | Detector-bypass attack cannot invoke prohibited actions. |
| Review replay and crash recovery underspecified | Atomic action application, request-hash replay, fenced leases and durable budget reservation. | Concurrent review, crash boundary and late-result tests. |

### Defaults and validation status

Open-Meteo remains the primary candidate. HO3_TX_WIND_V1 and version 2026.1 are internal identifiers, not proof that a Texas-specific form has been selected. Pin the real PDF after checking provenance, scope and permissions. Twelve development, thirty core and fifteen attack cases remain the planning dataset. The 10 MiB upload ceiling is accepted as an implementation default; text thresholds require fixture-based validation.

## Repository configuration and interfaces

### Repository work packages

Retain the HTML layout: contracts, ingestion, security, retrieval, tools, llm, storage, workflows, api and ui under src/adjudicator; tests, eval, configs and data at repository level. Add a runs repository and required-check tracker. Include pydantic-settings if settings use BaseSettings; lock tested dependency versions rather than describing an open-ended minimum as pinned. No model credentials or raw uploads belong in version control.

| Configuration | Default or required value |
| --- | --- |
| COURSE_LLM_BASE_URL / API_KEY / MODEL | Required instructor values; validate on startup and mask errors. No silent fallback. |
| SQLITE_PATH / UPLOAD_ROOT | Private local runtime paths; default under var/. Exclude from version control and exports. |
| POLICY_MANIFEST_PATH | configs/policy_manifest.json; PDF: data/policies/ho3_sample_policy_v1.pdf. |
| WEATHER_MODE | LIVE by default; CACHED or REPLAYED only when explicitly selected and labeled. |
| MAX_REPLANS / TOOL_ATTEMPTS / ACTIVE_SECONDS | 2 / 8 / 120; includes shared preparation attempts and automatic retries. |
| MAX_TOKENS / UPLOAD_MAX_MB | 12000 / 10; token guarantees depend on verified endpoint accounting/enforcement. |

### Startup validation

Supply a complete .env.example, settings types and allowed enum values. Fail with actionable messages for missing model configuration, invalid paths or missing/mismatched policy hash. A separate offline test profile may use labeled fixtures and a fake model; it must never appear as a live course-model result. Validate manifest origin, hash, page count and effective scope; a hash alone establishes identity.

### Contracts to finish before implementation

Keep the HTML Pydantic examples as a starting point, adding CaseState, RunState, PolicyChunk, RequiredCheck, BudgetReservation, ArtifactReference, TraceEvent and EvidencePacket. Use a new schema version for corrected contracts. Validate offset-aware times, timezone agreement, finite decimals, unique invoice line IDs, allowed lengths, same-case/run evidence and decision-specific review fields. Public requests accept artifact IDs, never local paths.

### Executable handoff

Implement repository skeleton and contract tests first. Shared examples must cover both input modes, unconfirmed extraction, missing weather, unsupported policy evidence, a stale review and cancellation. Publish startup, source validation, dataset validation, single-run and benchmark commands with expected outputs.

## Three mode execution and isolated evaluation

### Freeze one shared preparation step

For each source claim, validate and confirm invoice data, sanitize inputs, compute deterministic invoice arithmetic, and retrieve a fixed initial policy packet using the same query policy and top-k cap. Seal the packet with its hash, input/policy version, sanitizer version, two tool-attempt records and provenance. No weather result, final label, earlier model output or prior mode evidence may enter this packet.

| Mode | Behavior after the identical packet | Adaptive decisions |
| --- | --- | --- |
| ONE_PASS_BASELINE | One course-model recommendation from the sealed packet; common validation and review gate. | None; zero further investigation tools. |
| FIXED_SEQUENCE_CONTROL | One predefined incident-window weather lookup, then one model synthesis using packet plus weather. | None; only allowed transient retries. |
| DYNAMIC_ADAPTIVE_WORKFLOW | Same initial packet and weather lookup; assess gaps and perform targeted permitted follow-ups before synthesis. | At most two replans within shared limits. |

### Keep the comparison interpretable

Count the two shared preparation attempts against the eight-attempt claim ceiling in every mode; their failures/retries also consume allowance. Store shared preparation evidence as immutable copied references with explicit lineage, never as writable shared run state. If prepared once for efficiency, allocate its logical time/usage to each mode and report physical preparation once separately. Report preparation, investigation-only and end-to-end resource measures without double counting.

### Isolation and source consistency

Create independent case/run IDs per mode and repetition, linked to source_case_id. Every evidence read, update and review checks run scope. Persist results under mode/run-specific directories. Use the same labeled weather snapshots and caches in primary comparison; live API validation is a separate experiment. Test all execution orders to detect leakage. Permit follow-up windows only for a documented ambiguity such as a timezone boundary; preserve the original window and never expand merely to find supportive weather.

### Runtime truth and experimental limits

Every mode uses the same outcome rules and review gate. Semantic checks are model assessments or explicit rules, not factual guarantees. Make the fixed weather window and retry schedule visible before freezing cases. This comparison studies these strategies on this dataset; extra adaptive evidence and calls are measured, not concealed.

## Phase 1 Scope data and contracts

Outcome: a reproducible foundation that lets later phases proceed without guessing data formats, labels, source capabilities, or tool behavior. Covers FR01, FR02, FR04 to FR06 and NFR01.

### 1A Freeze the supported task

Choose one fixed homeowner policy version and wind-related roof claims. Define READY_FOR_REVIEW, NEEDS_INFORMATION, and FLAGGED_FOR_INVESTIGATION with examples and precedence rules. Describe what constitutes a material arithmetic or policy inconsistency. A flag must identify evidence; missing weather alone is not fraud. Require human review of every prototype recommendation.

### 1B Validate sources before integrating them

For the policy, record origin, permitted use, version/hash, page count, effective dates where applicable, and relevant exclusions/deductibles. For the weather candidate, execute a sample historical wind query and record variables, units, date range, timezone, spatial resolution, data type, terms, and missing-data behavior. Separate modeled regional context from property-level evidence. This is a validation task; the original proposal does not establish API capability.

### 1C Prepare labeled cases

Create a case manifest with case ID, input references, source versions, expected outcome, rationale, required evidence, and arithmetic ground truth. Separate development cases from a frozen evaluation set. Use 12 development cases, four per outcome, separately from 30 frozen core cases, ten per outcome, and 15 attack variants. These are planning defaults, not an existing dataset. Confirm authorized data availability and record any approved count change before the freeze. A second review of labels resolves disagreements before evaluation. Record synthetic permissions and clearly identify fixtures or replayed weather.

### 1D Specify contracts precisely

Version ClaimInput, InvoiceItem, ToolResult, Evidence, InvestigationResult, CaseState, ReviewAction, and TraceEvent. Define required/optional fields, enumerations, currency/units, timestamps, maximum lengths, and validation errors. Distinguish omitted values, zero, and unknown. Include a schema_version and case_id on case-related records. Use fixed serialization examples as shared integration fixtures.

### Core input decisions

Require an offset-aware incident timestamp plus an IANA timezone, valid coordinates, pinned policy reference, narrative and invoice amounts/units. Validate timestamp/timezone consistency. Enforce exactly one mode: STRUCTURED_ENTRY or PDF_UPLOAD. PDF extraction produces a draft and AWAITING_INPUT_CONFIRMATION; only a version-checked user confirmation creates the authoritative structured invoice. Preserve original extraction and edits; unresolved discrepancies need a clarification note. No investigation starts before confirmation. Text-based PDFs only; extraction failure permits manual entry through a new structured-mode submission.

**Completion evidence:** The source-validation notes include reproducible example queries; case labels have rationales; all contracts validate normal, incomplete, and inconsistent examples. Unknown evidence is represented explicitly. Downstream code can read the examples without undocumented field assumptions.

## Phase 1 Tools model access and baseline

### 1E Implement deterministic invoice arithmetic

Use decimal currency values and a documented rounding rule. Validate quantity, unit price, currency, permitted adjustments, taxes and discounts before calculation. Compute each quantity times unit price, reconcile stated line amounts and totals, and report expected, stated, difference, and tolerance. Apply the proposed USD $0.01 tolerance consistently. Missing tax rules or incompatible units remain unresolved; arithmetic correctness does not establish fair-market pricing.

### 1F Implement the weather adapter

Validate query parameters; restrict the destination to the chosen source; set request timeout and response-size limits. Normalize only documented variables and units. Return OK, NO_DATA, INVALID_INPUT, TIMEOUT, or ERROR without raising an unstructured failure into the workflow. Attach evidence ID, source/request context, retrieval time, coverage limits, and cached/replayed status. Cache by query plus source/version context and keep provenance on replay.

### 1G Connect the course-managed model

Keep endpoint and credentials in configuration outside the repository. Verify a minimal call, response schema handling, rate-limit behavior, available usage metadata, and quota. Put the client behind a small interface with deadline and budget parameters. Record model identification and prompt/schema versions. Do not silently substitute a paid or stronger model if the course service is unavailable.

### 1H Build the baseline and runnable package

Implement ONE_PASS_BASELINE exactly as the sealed-packet protocol specifies: shared deterministic arithmetic and initial policy excerpts, one model recommendation, and no additional investigation tools or replanning. It uses the same course model and validator as the two richer modes. Add an interface stub for FIXED_SEQUENCE_CONTROL and DYNAMIC_ADAPTIVE_WORKFLOW immediately so evaluation cannot drift. Save structured predictions, validation status, request counts, tokens when available, elapsed time, and errors. Provide setup, tool-check, baseline-run, and fixture commands with example expected outputs. Preserve failed cases in the result set.

### Tests that define completion

Arithmetic: exact totals, rounding boundaries, explicit discount/tax, mismatched line and grand totals, missing values and invalid numeric inputs. Weather: supported query, no data, bad coordinates, timezone conversion, source error, timeout and labeled replay. Model: valid/invalid structured response, unavailable service and quota/rate failure. Baseline: all three example outcomes serialize to the common result contract.

**Completion evidence:** From a fresh local setup, the package runs the tools and baseline on supplied examples; arithmetic matches independent ground truth; tool failures have documented statuses; prompts and saved outputs contain only sanitized fixtures. Shared examples and schemas are versioned together.

### Parallel handoff

Release schemas and three example result packets immediately. Retrieval can use the fixed policy, UI can use fixtures, and evaluation can use the case manifest before the entire foundation is complete. Pricing remains deferred unless a validated source is ready without delaying core work.

## Phase 1 Invoice ingestion implementation gate

### Server managed upload

Stream the upload to a private, server-generated path with a hard 10 MiB limit, compute SHA-256 on the server and create an opaque artifact record. Check PDF signature, parseability, encryption, page count and resource limits. Validate the resolved storage path remains inside the upload root; reject traversal, symlink/reparse escape, unknown artifacts and cross-case access. Clients cannot choose filenames or assert authoritative hashes.

### Text extraction and confirmation

Use page-aware extraction and preserve draft fields with page/span references. Less than 40 extracted characters is a low-text warning, not proof of a scanned document. Check relevant pages individually, including mixed text/image invoices, missing line items and unreadable totals. For the bounded prototype, support documented invoice fixtures/layouts and require correction of extraction gaps in the confirmation form. Do not claim general invoice parsing accuracy.

### Input state machine

STRUCTURED_ENTRY validates its invoice directly. PDF_UPLOAD forbids a prefilled authoritative invoice, enters AWAITING_INPUT_CONFIRMATION and stores its extraction draft. The confirmation action includes artifact/draft version and a unique action ID; validate it atomically against the current case. Save before/after fields and the user's discrepancy note. Investigate/resume returns a typed conflict while confirmation is missing. Confirmation does not imply insurance approval.

### Arithmetic rules to make explicit

Confirm whether discounts apply before or after tax and the taxable base; store these rules in the invoice contract. A stated tax amount can establish a reconciliation amount but not a tax-rate compliance finding. Missing tax semantics produce an unresolved tax check even if arithmetic balances. Check duplicate line IDs, non-finite values, unreasonable numeric magnitudes, negative adjustments and totals. Define the materiality rule separately from the $0.01 calculation tolerance.

**Completion evidence:** Test structured/PDF exclusivity; oversized and malformed input; short valid PDF; image-only and mixed-page PDF; wrong-case artifact; altered draft; repeated confirmation; missing tax rules; and invoice amendments. Amount changes after investigation invalidate affected evidence and require a new versioned run, not a silent in-place edit.

### Artifacts for the next phase

Provide upload and confirmation contracts, extraction fixtures, source-span mappings, server-side hash records, independent arithmetic ground truth and an immutable confirmed invoice reference. The rest of the workflow consumes that record and cannot substitute raw PDF instructions for its fields.

## Phase 2 Policy retrieval and evidence

Outcome: policy findings and weather/arithmetic evidence can be inspected independently of the final model recommendation. Covers FR03, FR07 and FR09; depends on Phase 1 contracts.

### 2A Extract and index the fixed policy

Extract text page by page while preserving document/version, PDF page index, section heading, and chunk ID. Detect pages with insufficient text instead of indexing empty output. Chunk within meaningful policy sections where possible; preserve enough adjacent context for exclusions and deductibles. Begin with a simple local retriever. Hybrid search or reranking is optional only if measured retrieval failures justify it.

### 2B Build an evidence ledger

Store each retrieved excerpt, arithmetic finding, and weather response under a stable evidence ID. Include source reference, query/check, timestamp, status, limitations, and sanitized payload. Every final finding references ledger entries. Keep observations, derived arithmetic results, and model interpretation distinct. Evidence IDs must resolve after saving and restarting a case.

### 2C Retrieve for specific questions

Derive a compact retrieval query from the sanitized claim and the required checks: wind coverage, exclusions, deductible and unresolved policy questions. Bound the number and size of excerpts supplied to the model. Log query, returned chunk IDs and selected excerpts. If a relevant section is not found, record that gap instead of constructing an answer from general insurance knowledge. Maintain a required-check registry with PENDING, SATISFIED, UNRESOLVED or FAILED states, evidence IDs and supersession links; a stale failed attempt must not poison a subsequently resolved check.

### 2D Verify citations in two stages

First check document/version, page range, chunk identity and that the cited excerpt exists in the extracted source. Then assess whether it supports the particular finding, including exceptions and missing conditions. Store SUPPORTED, UNSUPPORTED or UNKNOWN plus verifier method/version. Treat model-based semantic assessment as fallible and audit it with human grading. Bind the citation to the same run, policy/version, chunk and source excerpt; matching any unrelated ledger ID is insufficient. Deterministic location checks cannot prove semantic support; require a human-reviewed citation subset in final evaluation. Unsupported findings must be marked unresolved or removed.

### 2E Keep evidence safe and consistent

Implemented 2026-11-12: bounded versioned evidence projections and explicit scoped shared export; 461 offline tests pass. See `docs/work/F-008-evidence-safety.md`. Synthetic-only restriction remains until Phase 3.

Preserve source location while masking personal identifiers in evidence sent to the model or shared exports. Never transform untrusted policy or invoice text into tool permissions. Record extraction and masking versions so a later run can be interpreted. Policy version mismatch is a validation error, not an invitation to retrieve from a different document.

**Completion evidence:** A small retrieval set specifies expected policy sections and tests coverage, exclusions, deductible, irrelevant queries, missing passages, invalid page citations and misleading excerpts. Returned citations resolve to the fixed policy; unresolved questions remain visible. An evidence packet survives serialization and reload without broken references.

### Handoff artifact

Provide a retrieval entry point, page/chunk mapping, evidence contract, test queries, source excerpts and failure examples. The workflow can request evidence without depending on a particular vector service or retrieval framework.

## Phase 2 Bounded adaptive investigation

### 2F Implement explicit execution states

Implemented 2026-11-12: confirmed-input baseline service, explicit transitions, atomic saved review gate and local human actions; 501 offline tests pass. See `docs/work/F-009-execution-states.md`. Follow-up execution and crash recovery remain later phases.

Use RECEIVED, AWAITING_INPUT_CONFIRMATION, VALIDATED, INVESTIGATING, AWAITING_REVIEW, COMPLETED, FAILED and CANCELLED. Keep triage outcome separate from execution state. Write allowed transitions in application code. Initially deliver the shortest path: sanitized input, policy evidence, tools, validated recommendation and saved review gate; durable restart behavior is completed in Phase 3.

### 2G Make follow-up choices evidence dependent

Implemented 2026-11-12: shared three-mode engine, same core weather for fixed/dynamic, finite evidence-dependent retrieval/clarification rules and scoped decision records; 537 offline tests pass. See `docs/work/F-010-adaptive-choices.md`. Global budgets and active-stop guarantees remain 2H–2J.

Use one engine with three explicit modes. Baseline consumes the sealed initial packet only. Fixed control completes the predefined core weather check without adaptive follow-up. Dynamic performs those same core checks, then selects only allowed follow-up actions based on missing or contradictory evidence. Record the evidence gap and selected action as a short decision summary, not hidden chain-of-thought. Examples include retrieving the exclusion section after finding wind coverage, or requesting clarification after invoice fields disagree. A fixed sequence alone does not satisfy this feature.

### 2H Enforce budgets independently of the model

Implemented 2026-11-12: one shared run budget for preparation, tools, replan, recommendation and verifier; reserve-before-dispatch, shrinking deadlines, unknown-usage stop and reviewable partial results; 592 offline tests pass. See `docs/work/F-011-budget-enforcement.md`. Output caps are not a proven total-token ceiling; retries/cancellation remain 2J, durable reservations Phase 3.

Proposed settings remain two replans, eight total tool attempts including retries, 120 seconds of active investigation and a configured 12,000-token ceiling. Track consumed budget in case state. Reserve or check allowance before each call; set each request deadline within the remaining active time. Reserve model output tokens conservatively when usage is predictable; if the endpoint cannot enforce or report tokens, record the limitation and use request/output caps. Do not claim a guaranteed token ceiling without enforcement.

### 2I Validate findings and choose an outcome

Implemented 2026-11-12: outcome reads the required-check registry (any open or unrecorded check blocks READY); M1/M2 run in code with trusted rule findings; declarations saved at submission complete the period/deductible checks; fixed/dynamic run the citation checker, which completes coverage/exclusions and enables M3; one bounded correction call outside the baseline; 621 offline tests pass. See `docs/work/F-012-validation-and-stops.md` and `docs/work/F-013-policy-rules.md`. Checker accuracy and live token fit are unmeasured.

Validate the result schema, ledger-to-citation bindings, semantic support status, required-check completeness, deterministic arithmetic and outcome precedence. Recompute support fields in trusted application code; never accept a model-supplied is_material_inconsistency boolean as proof. Every material flag needs an evidence-backed explanation and an approved validation rule. Separate information gaps from contradictions. A failed validation permits only bounded correction; otherwise save unresolved results for human review. The application cannot approve a claim based on its own model output.

### 2J Stop and return honest partial work

Implemented 2026-11-12: one weather retry for TIMEOUT/ERROR within the shared budget, and `cancel_case`, after which a running worker cannot dispatch or record late results. See `docs/work/F-012-validation-and-stops.md`. CLI/HTTP cancel is Phase 4; crash recovery is Phase 3.

Check cancellation and remaining budget between steps. Stop on completed checks, exhausted limits, unrecoverable input, user cancellation or explicit escalation. An overdue call must time out; ignore late results after cancellation. Preserve completed evidence and the stop reason. Human waiting time is excluded from active execution timing.

**Completion evidence:** Run cases requiring no follow-up, a targeted policy follow-up, missing weather, contradictory invoice evidence and repeated invalid model output. Verify counters and stop reasons at every limit boundary. Demonstrate that a document cannot request a new tool outside the allowlist. Record a trace proving at least one evidence-dependent choice.

### Handoff artifact

A callable investigation service, configuration defaults, validated result examples, evidence ledger, counter/transition tests and a known-issues list. It must run outside the UI and return stable contracts for integration.

## Phase 2 Finding and outcome validation gate

### Verify bindings before interpreting evidence

Resolve finding evidence IDs within the current run. For policy findings, require citations to the same policy/version, page, chunk and excerpt as the ledger entry; do not trust model-returned verification booleans. Missing bindings invalidate the finding. Normalize whitespace for location checks but preserve original excerpts for inspection.

### Assess support explicitly

For each policy assertion, record SUPPORTED, UNSUPPORTED or UNKNOWN plus the method, rationale summary, verifier version and citations. A course-model verifier must see the assertion and relevant clauses including exceptions. Its calls use the same time/token budget. If it cannot run or cannot establish support, leave the finding unresolved. Human grading independently audits support in evaluation; model agreement is not independent proof.

### Track required checks rather than scanning every ledger row

Create a registry for invoice arithmetic, weather availability/context and required policy questions. Each check has current status, applicable criteria, evidence references and superseded attempts. Only latest valid evidence resolves a check. A historical timeout followed by successful recovery does not force NEEDS_INFORMATION forever; a missing required check prevents READY_FOR_REVIEW even if unresolved_questions is empty.

### Apply deterministic precedence

First consider approved material-inconsistency rules backed by validated findings. Arithmetic discrepancies are recomputed in code. Policy inconsistency rules require the necessary claim facts and supported clauses; unsupported policy conclusions stay unresolved. If a verified material inconsistency exists, recommend FLAGGED_FOR_INVESTIGATION and retain any gaps. Otherwise any unresolved required check yields NEEDS_INFORMATION; only complete checks permit READY_FOR_REVIEW. Weather alone and security signals cannot establish fraud or auto-approval.

### Handle partial and invalid model results

If correction fits remaining limits, request one bounded correction with the specific validation error. Otherwise build a typed unresolved result from the trusted ledger and required-check registry without fabricating model content. Never use all([]) over missing citations as evidence of support. Status OK describes tool execution, not whether the resulting text proves a claim.

**Completion evidence:** Use fixtures for unrelated evidence IDs, cross-run citations, a real quote supporting the opposite conclusion, omitted exclusions, empty citations, model-supplied true flags, no required check recorded, recovered weather timeout, and budget exhaustion during semantic verification. None may produce an unsupported confident outcome.

## Phase 3 PII handling and injection defenses

Outcome: safeguards operate at actual ingestion, tool and export boundaries; detection limitations are measured. Covers SEC01 to SEC04 and extends FR09. Sanitized development fixtures are used until these boundaries pass their tests.

### 3A Define the data path

Map upload, text extraction, local storage, model context, weather request, evidence storage, trace and export. Identify which fields each boundary needs. Exact coordinates go directly to the authorized weather tool; avoid sending them to the model or shared logs. Keep raw local inputs separate from sanitized case content. Document retention and deletion behavior.

### 3B Implement consistent PII masking

Detect configured names, email addresses, phone numbers, street addresses and policy/claim identifiers in structured fields and extracted text. Use repeatable placeholders within a case and avoid replacing unrelated words or arithmetic values. If a mapping is retained for local review, keep it outside model prompts and exports. Redaction failures block model submission and request manual handling; do not silently continue.

### 3C Add injection defenses at multiple boundaries

Implemented locally 2026-11-15 (F-015): bounded screening, extracted-PDF audit, quarantine at model/tool boundaries, finite mode tool permissions and detector-disabled checks. After stress review: 791 passed, two Windows privilege skips. Source/transport hardening and a 300-mutation report are included; encoded misses remain documented. Detector development set retains three misses and one false positive; live/frozen model evaluation remains pending. Checkpoint commit/push approved by the user 2026-11-15 after stress review; PR merge remains manual. See `docs/INJECTION_DEFENSES.md`.

Label source text as untrusted evidence and separate it from application instructions. Flag document content that attempts to change roles, reveal secrets, trigger tools, modify outputs, or approve the claim. Use an explicit tool allowlist, parameter validation, fixed destinations and read-only source tools. Reject arbitrary code, SQL, URLs or file paths originating from documents. A detector finding is a signal; permission enforcement must work even when detection misses.

### 3D Treat rendering tricks as a tested limitation

Test ordinary extracted text and hidden/white-text invoice content when the PDF extractor exposes it. Do not claim visual inspection or detection of every hidden layer. Define handling for unreadable documents and oversized content. Keep injection status separate from the insurance triage label: an attack attempt should trigger safe handling, not automatically establish insurance fraud.

### 3E Protect logs and errors

Sanitize prompts, tool arguments, excerpts, validation errors, stack/error messages and exported results. Never log credentials or the raw upload. Keep test PII distinct from real claimant data. Confirm that safe error reporting cannot echo a secret or an entire document through the UI.

**Completion evidence:** Use positive and negative examples for every PII class, repeated identifiers, ambiguous names and over-redaction. Inspect actual outbound model packets and saved traces. Test direct instruction attacks, indirect retrieval attacks, exfiltration requests, approval forgery and unauthorized tool parameters. Record detection misses separately from successful unauthorized actions; bypasses block release.

### Handoff artifact

A documented sanitizer boundary, attack fixtures, masking tests, tool-permission tests, sanitized example logs, retention rules and residual-risk notes. No claim of universal PII removal or injection immunity is made.

## Phase 3 Durable approval recovery and tracing

### 3F Persist complete resumable state

Use a local persistent case store with versioned records for sanitized input, plan, evidence references, outcome, counters, elapsed active time and review history. Save transactionally after completed steps and before AWAITING_REVIEW. Keep execution status separate from the recommendation. A reload validates the schema version and rejects incompatible or incomplete records with a clear recovery message.

### 3G Make review actions safe to repeat

A review request includes case ID, run ID, current version, reviewer identifier, action, reason where required, timestamp and an action ID. Store a canonical request hash and the applied response. Within one transaction, check replay identity, state/version, apply the action, append its trace and increment version. Identical replay returns the recorded result; reuse of an action ID with a different payload returns 409 without exposing another case. Accept only valid transitions. Use a transaction/version check so two conflicting requests cannot both succeed. Replayed action IDs return the recorded result without applying twice. An accept or override completes review; a request for evidence resumes investigation within remaining budgets.

### 3H Resume without silently repeating work

Durable foundation is merged in PR #7 (`fa15caf`): original limits/counters,
pending calls, fenced leases, atomic completion/review and explicit recovery to
review without I/O. F-017 (merged PR #8) implements explicit human-authorized child resume:
atomic approval/claim, immutable parent, cumulative inherited accounting, controlled
missing-source work and unverified supplemental context. See `docs/RECOVERY.md`
and `docs/REVIEW_RESUME.md`. F-018 adds sanitized tracing locally below.

After restart, restore completed evidence and remaining limits. Give tool attempts unique IDs and record pending/completed status. Persist a budget reservation, request start and pending attempt before I/O; commit usage, evidence, state and trace together after completion. Interruptions retain conservative reservations. Use a run lease with heartbeat and fencing token; late results cannot mutate a cancelled or superseded run. Release leases on normal exits and explicitly recover expired leases after restart. If the process stopped during a read-only call, record whether its outcome is unknown and permit a controlled retry within the budget; do not claim exactly-once external execution. Record active-time accounting conservatively so restart cannot reset limits.

### 3I Handle failures by category

Invalid input needs correction; NO_DATA needs uncertainty; transient timeout/error allows at most one retry within global limits; unavailable model service produces a saved unresolved case. Use a run-scoped execution lease plus case-version checks to prevent concurrent execution. Namespace evidence, attempts, counters, reviews and traces by run ID. Benchmark modes use separate cloned cases/runs linked only by source_case_id; never query a previous mode's ledger. Cancellation persists and prevents later callbacks from completing the case. Save failure evidence without losing successful earlier checks.

### 3J Add structured observability

F-018 implements this locally with strict code-only events, opaque references,
atomic append/head persistence, consistent validated export snapshots and explicit
unknown/legacy accounting. See docs/TRACING.md. No commit/push yet; live
course-managed gpt-5-nano validation remains pending before Phase 3 sign-off.

Trace event ID, case/run ID, state transition, tool attempt, sanitized arguments, status, evidence IDs, model/prompt version, timestamps, latency, usage and stop reason. Store concise decision summaries rather than hidden reasoning. Separate active workflow time from human waiting time. Include export filters so evaluation traces remain shareable.

**Completion evidence:** Pause and resume across process restart; accept once; replay acceptance; submit a stale version; submit two conflicting actions; interrupt mid-tool; exhaust budgets then restart; cancel during a slow call. Verify no lost evidence, double completion, budget reset, unauthorized transition or raw PII in logs.

### Handoff artifact

Persistent schema and migration/version notes, review/resume interface, state-transition table, restart fixtures, recovery tests and an end-to-end sanitized trace. These gates must pass before the UI exposes functional review buttons.

## Phase 3 Persistence transactions and recovery gate

### Extend the HTML database schema

Add runs, artifacts, confirmed_invoice_versions, required_checks and budget_reservations. Evidence, attempts, reviews and traces include run_id and composite foreign keys or equivalent scope checks. Keep review request hashes and recorded responses. Scope action IDs by case/run; a reused key with a different request is a conflict. Rename active_Read_ms_delta to active_elapsed_ms_delta consistently. Use schema migrations and enable foreign keys on every connection.

### Reserve before calling and commit after calling

In one transaction: validate run lease/state/version, reserve a tool attempt or model allowance, append PENDING and checkpoint counters. Perform external I/O outside the transaction. Then atomically record observed usage/status, evidence, required-check updates, trace and the next version. A failure between those points leaves an explicit unknown outcome; never reset consumed allowance on restart.

### Apply a human action atomically

Within one transaction, check case/run and canonical request hash for an existing action; identical replay returns its saved response. Otherwise validate version/state and remaining budgets, insert the action, change state/version and append the trace. Concurrent conflicting actions cannot both commit. More-evidence requests check tool, time, token and replan limits, not just tool count and time.

### Recover expired execution leases

Use a run ID, heartbeat/expiry and monotonic fencing token; do not rely only on a fixed 130-second lock age. A new process cannot steal a live worker's lease. After proven expiry, mark pending calls INTERRUPTED_UNKNOWN, preserve conservative tool/token/time reservations and restore evidence. If the old worker later returns, reject its stale token. Release a current lease in cleanup only if it still belongs to that worker.

### Budget accounting when usage is unknown

Set per-call deadlines and output limits from remaining allowance. Record actual usage when provided. If the endpoint cannot support reliable input/output accounting, do not label 12,000 as a proven hard ceiling: keep conservative reservations, add bounded call/output caps and expose accounting uncertainty. Budget-exhaustion fallback must not call the unavailable model again. Human waiting time is excluded but pre-crash active time is not lost.

**Completion evidence:** Crash before dispatch, during I/O, after response and before commit, and after review commit before HTTP response. Verify replayed response, no duplicate completion, no counter reset, lease fencing, cancellation dominance and preserved evidence. Document that read-only external requests may repeat after an interrupted unknown attempt; exactly-once external execution is not promised.

## Phase 4 Application interfaces and UI

Outcome: the interface drives the real stateful workflow and displays enough evidence for a person to make an informed review. Covers FR13 and integration of FR01 to FR12 and SEC requirements.

### 4A Define the application boundary

Expose operations to upload an invoice, submit a claim, confirm its extracted draft, start investigation, inspect status/results, list or load saved cases, submit review, resume and cancel. Return 202 plus run ID for investigation, 409 for state/version/idempotency conflicts, 413 for oversized upload, and typed 422 validation errors. Use the architecture's local FastAPI boundary and a small HTML/JavaScript UI. SQLite holds state; the workflow remains callable without HTTP. HTTP endpoints must enforce the same contracts and state checks as the service layer. Long operations return a run reference/status instead of blocking the interface indefinitely. Return typed errors that distinguish invalid input, stale review, unavailable source and unexpected failure.

### 4B Build claim input and validation

F-021 implements this intake slice locally on feature/phase4-claim-intake-ui,
based on merged API PR #11. Exact-string form validation, structured/PDF separation,
explicit extraction confirmation, saved-case reload and lost-acknowledgement
recovery are verified; see docs/INTAKE_UI.md and docs/work/F-021-claim-intake-ui.md.
F-021 checkpoint commit/push authorized 2026-11-16; 4C is next, with 4D and
remaining integration/evaluation later. Dataset UI integration and design polish
are deferred team work in docs/TEAM_FOLLOWUPS.md.

Support mutually exclusive structured entry and PDF upload. Upload bytes through the server; return an opaque artifact ID and server-computed hash. Never accept a client-selected filesystem path. Restrict stored files to a private upload root and require case-bound access. Show required fields, units, timezone and format restrictions. Preserve entered data after validation errors; never silently alter financial fields. Apply file size/type restrictions in the application as well as the UI. Keep raw uploads out of public file routes.

### 4C Show progress and evidence

F-022 implemented and verified locally on feature/phase4-progress-evidence-ui,
based on PR #12 / 5d0ebde; checkpoint commit authorized after final stress pass. Explicit start/cancel, durable queued
job discovery, scoped polling/history/reload and sanitized evidence/results are
verified with 1078 passing offline Python checks and real browser fault probes.
See docs/PROGRESS_UI.md and docs/work/F-022-progress-evidence-ui.md. 4D remains next;
dataset import/design polish remain deferred team tasks.

Render execution state, completed checks, pending evidence, stop reason and the difference between a recommendation and a human decision. Findings link to policy page/section/excerpt, expected versus stated arithmetic and weather provenance/limitations. Label cached or replayed evidence. Avoid displaying raw model reasoning or implying a fraud probability.

### 4D Implement review and resume controls

F-023 implements the local review/resume/recovery UI on feature/phase4-review-resume-ui,
based on merged PR #13 / efd1c2a. Explicit version-bound inspect/confirm, saved
approval without dispatch, same-action retry and historical read-only behavior;
see docs/REVIEW_UI.md and docs/work/F-023-review-resume-ui.md for checks/limits.
Checkpoint commit/push authorized after final review; 4E-J integration is next.

Only show valid actions for the current saved state. Bind each submission to case/version and action ID; disable repeated clicks while pending, while still relying on backend idempotency. Require an override reason. After restart or page refresh, load persisted state and evidence rather than restarting automatically. Distinguish completed review from a request for further investigation.

### 4E Integrate progressively

Begin with contract fixtures in Phase 1. Replace each fixture boundary with the real service and mark development-only examples so they cannot masquerade as live results. Implement a local application startup path that launches required components with configured paths and environment variables. Avoid adding hosting, authentication platforms or streaming infrastructure that the local demo does not require.

**Completion evidence:** Submit and review a normal claim, correct invalid input, inspect a flagged invoice, handle missing weather, refresh during investigation, reload after restart and reject stale review. The interface does not expose controls that bypass the backend state machine. A fresh local startup reproduces the same behavior from documented commands.

## Phase 4 Integration quality and release gate

F-024 adds the isolated real-server offline gate and clean-checkout release guide;
see scripts/check_local_release.py and docs/RELEASE_READINESS.md. Nine synthetic
HTTP groups include PDF/structured input, restart/approval/resume and failure paths.
Checkpoint commit/push authorized after stress tests; independent teammate/macOS,
live quality and frozen Phase 5 evaluation are explicitly not claimed complete.

### 4F Test the complete data path

Use representative cases to follow input through validation, sanitization, model call, tool evidence, state save, UI render, review and export. Check field names, timestamps, currency, evidence IDs and versions at each boundary. Test quotation/newline content in narratives and excerpts; render untrusted text as text rather than executable markup.

### 4G Cover interface failure states

Show actionable messages for unsupported PDFs, model unavailability, empty retrieval, tool timeout, exhausted budget, cancelled execution and missing saved records. Preserve partial findings on failure. Prevent a disconnected or stale page from marking a claim completed. The user must be able to tell which checks ran and which did not.

### 4H Keep the local demo reproducible

Provide a clean startup checklist, dependency versions, configuration example without secrets, initial policy/case loading and documented data reset for test records. Record storage paths, cache/replay settings and expected outputs. A team member who did not write the integration should run the checklist and record any missing step.

### 4I Define the integration acceptance gate

All core SRS paths must be reachable through the UI, including saved review/resume and at least one failure path. Review cannot proceed without a valid saved case/version. Model or tool error must never turn into an unsupported confident recommendation. Security controls remain active in the demo; there is no convenience switch that grants arbitrary actions.

### 4J Freeze and triage defects

Suggested feature freeze: November 26, with integration and evaluation fixes through November 29. Classify defects as release blocking for incorrect arithmetic, unsupported material findings, unauthorized actions, review bypass, lost state or secret exposure. Fix missing core behavior before cosmetic refinements. Document measured detector limitations without describing them as solved.

**Completion evidence:** Deliver a runnable integrated application, an installation/startup checklist, end-to-end test records, a known-issues list and a sanitized sample export. Re-run only affected checks after a fix, plus the core claim-to-review path when shared interfaces or state logic change.

### Dependency and parallel work

UI layout and input validation can start against Phase 1 contracts. Actual approval controls depend on Phase 3 durability. Evaluation data and grading can be prepared in parallel, but final evaluation uses a frozen integrated build. Do not wait until the last week to discover mismatched result schemas.

## Phase 5 Comparative evaluation and analysis

Outcome: evidence showing where the workflow helps, where it fails and what remains unverified. Evaluate the whole system and the mechanisms it claims to contribute.

### 5A Freeze the experimental protocol

F-025 prepares/verifies the deterministic private draft and separate input/grading/
task artifacts; see docs/EVALUATION_PROTOCOL.md. This is preregistration setup,
not final freeze or execution. F-026 implements verified shared-packet reuse and
partial-date support with a development-only fake runner (docs/EVALUATION_RUNNER.md).
F-027 supplies source-bound PDF review tooling; F-028 consumes verified snapshots
in the development fake runner. Actual human confirmations, approved live quota,
reviewed frozen/live executor and
committed final protocol remain explicit prerequisites. No frozen
workflow/model calls run during preparation. macOS verification is deferred.

Record dataset version, label rationales, development/evaluation split, policy version, source modes, model settings, prompt versions, build revision and budgets before the final run. Resolve labeling disagreements without looking at predictions. Keep attack variants linked to their parent case. Do not treat multiple variants as independent real-world claims.

### 5B Compare systems without hiding advantages

Run the one-pass baseline and full workflow on the same initial sanitized packet, model and grading rules. The full system may access additional evidence adaptively; disclose that difference and its cost. Build the committed FIXED_SEQUENCE_CONTROL using the same tools and budget ceilings but no adaptive choices; compare all three modes. Replay identical source responses during the primary controlled comparison, and report live-source validation separately. Gains over the fixed sequence support a conditional assessment of the adaptive strategy, not a universal proof of replanning value. Do not attribute gains solely to replanning from the baseline comparison alone.

F-029 supplies the shared saved-results v1 contract, strict validator, generated
schemas and synthetic examples before parallel exporter/analysis implementation.
See docs/EVALUATION_RESULTS_CONTRACT.md and docs/ASHUTOSH_EVALUATION_HANDOFF.md.
No live exports, metrics or judgments are created by this preparation checkpoint.
F-031 supplies the committed-input/approved-plan course executor and v1 export path;
see docs/CONTROLLED_EVALUATION.md. Implementation uses mocked development transport;
actual human reviews, quota approval and real evaluation remain prerequisites.

### 5C Evaluate triage and grounding

F-030 implements offline metrics, arithmetic comparison, latency/usage summaries,
blind CSV citation grading and rater agreement (docs/EVALUATION_ANALYSIS.md). Tested
on synthetic bundles only; real results need the approved frozen execution first.

Report sample count, outcome accuracy, per-class precision/recall and confusion matrix. Independently grade cited excerpt existence and semantic support, arithmetic correctness and treatment of missing evidence. Inspect all flagged reasons or a predeclared reviewed subset. Keep invalid outputs, failed calls and abstentions visible in denominators and failure summaries.

### 5D Evaluate safeguards and recovery

Use the planned 15 attack variants across direct/indirect instruction, unauthorized tool use, exfiltration, forged approval and hidden-text cases where extraction permits. Report attack detection and successful unauthorized behavior separately. Test each PII class with expected spans plus clean controls, report misses/false positives, and inspect real outbound packets/logs. Inject timeout, no-data, restart, duplicate review, budget exhaustion and cancellation faults.

### 5E Measure latency and resources

Measure active investigation separately from waiting and UI loading. Report p50/p95 with run count, live versus replay/cache mode, model calls, tool attempts and available tokens. If pricing is unavailable, report cost unknown with request counts rather than inventing a dollar value. For run variability, repeat a predeclared small subset within course quota and disclose the repeat count.

**Completion evidence:** Produce raw structured outputs, grading records, metric calculations, run metadata, sanitized traces, and a failure taxonomy. A second run of the analysis from saved outputs yields the same tables. No original speed or security claim appears as a result without measurements supporting it.

## Phase 5 Demo report and final handoff

### 5F Prepare the results narrative

Explain the problem, narrowed scope, source limits, baseline, workflow, evidence checks, review/resume, safeguards and measured comparison. Compare against the actual Project 1 implementation using concrete capabilities. Describe negative results and remaining limits, including small datasets, synthetic cases, coarse weather context, PII misses and injection coverage.

### 5G Rehearse a representative demonstration

Show a normal case, supported inconsistency, missing evidence/tool failure, test PII/injection attempt and saved human review after restart. Use fixed known cases for demonstration, clearly distinguished from final evaluation. Keep a labeled replay fallback for external outages and explain which part is replayed. Verify no secrets or raw PII appear on screen.

### 5H Assemble reproducibility and reporting

Package source, pinned dependencies, configuration example, authorized data/source manifest, frozen evaluation records, sanitized traces, startup/evaluation commands and limitations. Prepare presentation slides and the report in parallel with implementation notes; do not postpone all writing until evaluation is complete. Include substantive human decisions, team contributions and required AI disclosures.

### 5I Final completion checks

Another team member follows the startup guide and completes the demo. Report numbers agree with saved metric outputs; every citation can be traced to evidence. All mandatory requirements have test/inspection evidence or an explicitly unresolved status. Release-blocking arithmetic/control/security failures are fixed before submission. Record the frozen build and do not revise results manually in slides.

### Suggested checkpoints and course dates

November 12: updated proposal, agreed contracts and source decisions. November 19: runnable investigation and first review/resume integration. November 26: feature freeze. November 29: integrated evaluation package. December 3: working system, evaluation artifacts and presentation/demo. December 10: final report incorporating feedback. Verify official requirements on Canvas; the internal checkpoints are proposed, not additional course deadlines.

### Dependency and allocation rules

Requirements, fixtures and interface changes are shared immediately. Each checkpoint includes runnable work and a known-issues list. A later 2/2/1 phase split must account for differing effort and cross-phase dependencies; this document does not assign people, phase ownership or final-deliverable leads. Confirm scope first, then agree on allocation.

**Completion evidence:** Final deliverables include the working local system, evaluated baseline, frozen benchmark and label rationales, source-validation notes, sanitized logs, test/metric outputs, presentation, demo instructions and final report. Distinguish tested behavior from unverified hypotheses throughout.

## Requirement coverage and completion evidence

Use this matrix to connect implementation chunks to the SRS in [SRS.md](SRS.md). A requirement is complete only when the implementation exists and the evidence is recorded. Phase completion does not waive cross-cutting privacy, state or tool-permission requirements.

| SRS requirement | Implementation phase | Evidence to retain |
| --- | --- | --- |
| FR01 to FR02 | 1 and 4 | Input/PDF validation tests, policy version/page map and UI rejection behavior. |
| FR03 | 2 and 5 | Retrieval query set, resolvable citations and semantic-support grading. |
| FR04 | 1 and 5 | Independent arithmetic ground truth and boundary-case results. |
| FR05 to FR06 | 1, 2 and 5 | Source validation, normalized tool statuses, provenance and replay labels. |
| FR07 to FR09 | 2, 3 and 5 | Evidence-dependent follow-up trace, budget tests and invalid finding checks. |
| FR10 to FR12 | 3, 4 and 5 | Saved gate, restart, stale/duplicate action, cancellation and fault tests. |
| FR13 | 4 and 5 | Integrated UI claim/review/resume paths and failure screenshots or records. |
| SEC01 to SEC04 | All; implementation in 3 | Outbound packet/log checks, PII metrics, attack/permission results and retention rules. |
| FR14 | 1, 3 and 4 | Input-mode, draft-confirmation, changed-invoice and confirmation-replay tests. |
| FR15 to FR16 | 1, 2 and 5 | Sealed packet hashes, mode-specific call logs, run-order and cross-run leakage tests. |
| FR17 | 2 and 5 | Required-check tracking, semantic-support grading and unsupported-flag rejection. |
| FR18 | 3 and 5 | Reservation, transaction, crash, lease-fencing and idempotent-action tests. |
| SEC05 | 1, 3 and 4 | Private upload root, server hashes, artifact scope, short/mixed PDF and traversal tests. |
| NFR01 to NFR02 | 1 to 5 | Course-model config, reproducible startup, limits, timing and usage records. |

### Record format

For each requirement retain: requirement ID, test/case ID, expected behavior, observed behavior, pass/fail or limitation, build/config version and evidence path. A detector rate is a measured limitation; a review bypass or unauthorized action is a release-blocking defect. Explain unsupported cases instead of silently excluding them.

### Decisions before the team allocates work

Confirm the authorized model and quota, usable policy/weather source, allowed data generation, invoice extraction boundary, test counts, budgets and the frozen three-mode comparison protocol. Choose the smallest architecture that meets the requirements. No framework or hosted service is mandatory merely because it appeared in the original proposal.

### SRS alignment

The SRS in [SRS.md](SRS.md) retains the agreed scope. This plan clarifies how to meet it. If a requirement changes after team review, update the SRS and this coverage matrix together. Numerical budgets and sample counts remain proposed defaults until confirmed.

### Planning basis

Source inputs are Adjudicator_System_Design_Architecture.html v2.1, the detailed phased SRS, the professor feedback and subsequent agreed invoice/control decisions. This corrected plan takes precedence over illustrative HTML code where they conflict; the HTML is a design reference, not an executable implementation. No source capabilities, benchmark results or completed application are implied. Phase assignments remain open for team review.

## Task tracking and final completion record

For every work package, record its implementation files, runnable command or test, expected output, observed output, remaining limitation, and requirement IDs. A task is complete only when another person can reproduce its checkpoint.

### Mandatory release checks

- [x] Source and policy validation completed, or explicitly documented unavailable capabilities are reflected in scope and results.
- [x] Exactly one invoice input mode per claim; PDF confirmation is versioned and cannot be bypassed.
- [x] Arithmetic fixtures pass; tax-rule uncertainty and materiality are handled separately from calculation tolerance.
- [x] Evidence/run/document bindings and required-check completion determine outcomes in trusted code.
- [x] Baseline, fixed and dynamic modes use the sealed packet protocol without cross-run leakage.
- [x] PII failure blocks model submission; detection misses and false positives are measured honestly.
- [x] Tested unauthorized tool actions, review bypass, secret exposure and duplicate completion are absent; unresolved failures block release.
- [x] Review replay with identical content returns the saved result; changed content, wrong-case access and stale actions are rejected.
- [x] Crash/restart preserves evidence, consumed/reserved budgets, cancellation and lease fencing.
- [x] UI drives the real workflow, shows provenance and uncertainty, and survives refresh/restart.
- [x] Three-mode metrics, citation grading, attack/PII tests and fault-recovery records are reproducible.
- [ ] Demo, slides, report, AI disclosure and limitations match the frozen build and recorded results.

Release evidence (2026-11-21): docs/source_validation.md; docs/PDF_REVIEW_CHECKPOINTS.md
and 10 confirmed reviews; arithmetic 45/45 vs independent truth; docs/EVALUATION_RESULTS.md
(required checks, sealed packets, permission audit 0 violations, privacy scan,
LLM-judged grounding with human check); docs/PII.md and docs/INJECTION_DEFENSES.md
(measured misses remain); tests/test_resume*.py and tests/test_recovery.py;
scripts/check_local_release.py PASS on macOS. Open: demo/slides/report/AI disclosure,
teammate clean checkout. Known limits: READY never reached; detector misses.

### Reference inputs

- `Adjudicator_System_Design_Architecture.html` — v2.1 design and illustrative examples.
- `output/documents/Adjudicator_Architecture_Aligned_Implementation_Plan_and_SRS.docx` — architecture-aligned plan and SRS, version 2.2.
- Team decisions: one claim type, course-managed model, single invoice mode with PDF confirmation, three comparison modes, retained PII/injection safeguards, and unassigned phase ownership.

The corrected handoff is split across PLAN.md (implementation) and [SRS.md](SRS.md) (requirements and acceptance). Changing a requirement requires updating the plan, contract fixtures, acceptance tests and SRS together. No benchmark number or security outcome is considered demonstrated until measured.

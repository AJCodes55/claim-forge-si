# Execution flow

The claim form combines its calendar date, hour, minute, AM/PM and time zone
before calling the existing structured or PDF submission path. The browser
resolves the offset for that local time and asks for an occurrence when the
clock repeats an hour. The API checks the timestamp against the incident time
zone before persistence, as it does for CLI and direct API submissions.

The offline claim form maps its sample property address (a real public address near the fixture point) in the browser.
The live form sends the typed, possibly partial, address to `POST /api/address-lookup`
after a pause in typing. The endpoint queries Photon and returns candidate labels
and coordinates. Selection supplies the existing `ClaimInput.location`
coordinate pair for structured or PDF intake. The weather adapter uses that
pair with the incident time. Claim storage and reload use coordinates.

How calls actually travel between files. Update the affected path whenever a change alters who calls what. Mark paths under active change with **[CHANGING: work file]**.

## 1. CLI baseline run (`uv run adjudicator baseline <claim.json>`)

1. `cli.main` parses args, builds `Settings()` from `.env`.
2. `ClaimInput.model_validate_json` validates input; `--chunks` loads explicit fixture chunks, otherwise `load_policy` validates the pinned source. Inside a SQLite connection, `ingestion.intake.submit_claim` creates RECEIVED then VALIDATED (structured) or AWAITING_INPUT_CONFIRMATION (PDF) in one transaction. Existing case IDs are rejected rather than overwritten.
3. `workflows.investigation.investigate_case` validates the requested mode and loads the expected case version and calls `investigation_inputs`; unconfirmed PDFs cannot enter investigation. Confirmed amended invoice versions supersede the original claim invoice without changing historical versions.
4. The service selects bounded policy questions through `retrieve_questions` (12 unique chunks / 18K characters, at most two whole excerpts per question), recording queries, source/extraction version and explicit gaps. `build_packet` validates policy/version, runs invoice arithmetic, creates source evidence and private masking metadata, then seals the packet. No source content can grant a tool permission.
5. A version/invoice guard claims INVESTIGATING with run identity and the requested mode. `ledger.create_run` persists sealed source evidence; `checks.initialize_checks` seeds six scoped checks. Only then is the fake/live client created. No model call holds a database transaction.
6. `run_mode` → shared `engine.run_engine` selects the explicit mode; baseline verifies seal/masking metadata, rejects privacy/reference collisions and projects the actual outbound evidence using `baseline-v4`. Model citation proposals contain only evidence ID/displayed quote. Unique projected quote spans resolve to original source before canonical citation construction; fabricated/ambiguous proposals remain unresolved. Outcomes still come from M1/approved application rules, not the proposed model label.
7. Fixed/dynamic add the scoped evidence described below and use the same masked recommendation parser. The service rechecks run ownership, binds `InvestigationResult.case_version` to the INVESTIGATING snapshot and calls `validate_policy_result`. Actual-index citation checks save immutable support audits. Baseline uses no extra semantic client: unsupported/unknown policy conclusions are removed and remain visible in audits/unresolved issues. Full required-check/outcome gating remains 2I.
8. The service's review-gate transaction rechecks the same case/run/version, validates/persists the result through `ledger._save_result`, snapshots required checks/evidence IDs/counters/outcome/stop reason and decision summaries, and saves AWAITING_REVIEW at the next case version. Both writes roll back together on failure. A newer cancellation/version prevents late results from entering review. Typed model failures are valid partial recommendations for human review; unexpected exceptions preserve prior evidence, mark the still-owned case FAILED and propagate.
9. CLI writes the unchanged private `InvestigationResult` JSON to `var/runs/<run_id>.json`. `load_packet` still checks historical seals; all ledger reads require case/run scope. SQLite errors remain generic. Full worker recovery after interruption is Phase 3; a crash can leave INVESTIGATING, and completed calls must not be blindly repeated.

## 2. PDF invoice intake (library path; UI/API in Phase 4)

1. `ingestion/pdf.store_upload(conn, root, case_id, stream, max_bytes)` → streams to `var/uploads/art_<hex>` (0600, O_EXCL|O_NOFOLLOW), SHA-256, `_validate_pdf` → `artifacts` row.
2. `ingestion/intake.submit_claim(conn, root, claim)` → `_add_invoice` for structured, or `pdf.extract_draft` → `invoice_drafts` row, state AWAITING_INPUT_CONFIRMATION.
3. `intake.confirm_invoice(conn, PDFConfirmationRequest)` → idempotent by `action_id` + request hash (`actions` table); `_differs` requires a discrepancy note when edited or gaps existed → `confirmed_invoices` row, state VALIDATED.
4. `intake.investigation_inputs(conn, case_id)` → `(ClaimInput, InvoicePayload, version)` → caller passes the invoice into `build_packet(..., invoice=...)`.
5. Amendments: `amend_structured_invoice` / `redraft` create new versions; never edit in place.

## 3. Weather check (`adjudicator weather-check`, later the adaptive workflow)

`tools/weather.fetch_wind(lat, lon, time, tz, mode=...)` → validates inputs → query key = SHA-256 of `[SOURCE_VERSION, params]` → REPLAYED reads `data/weather_fixtures/<key>.json` (missing = ERROR, never a silent live call); CACHED reads `var/weather_cache/`; else `_fetch` (5 s timeout, 1 MB cap) → `ToolResult` with provenance (grid cell, window, data type).

## 4. Dataset build and checks

`scripts/build_cases.py` (manual run) → `build_invoice` (independent Decimal arithmetic) → writes `data/cases/{core,attack}_cases.json`, PDFs via `tests/pdf_factory.make_pdf`, blinded copies. `tests/test_cases.py` loads all three sets and runs each case through `check_invoice`, the PDF intake path, weather replay, and the `FREEZE.json` hash check.

## 5. Required-check recovery (`storage/checks.py`)

`get_check` / `list_checks` return the latest revision; `list_check_history` returns prior revisions. `record_check` validates evidence and question-to-source bindings within the current case/run, then uses `BEGIN IMMEDIATE` and `expected_revision` to append a replacement. The registry computes superseded attempt IDs. An identical earlier attempt returns its recorded historical response without changing the latest revision; changed-payload reuse or stale new attempts conflict. Saved records are validated again on reload. Policy SATISFIED writes remain disabled until complete required-check criteria are implemented; a narrow supported assertion is not sufficient.

## 6. Optional semantic support (`verification/policy.py`)

`assess_policy_finding` first recomputes source/run/policy/version/page/chunk/section/text/quote bindings; whitespace is normalized only for quote existence, and model flags are ignored. It requires complete same-section context, including exceptions, already present in this run; no hidden retrieval or truncation. An explicit semantic client may make one call within the supplied output/time allowance. Invalid/unavailable/late replies, missing conditions, unavailable usage or reported over-budget consumption become UNKNOWN. No fallback call is made. Assessment records retain assertion identity, corrected citations, source hash, method/version/rationale, context IDs and counters.

`validate_policy_result` shares the remaining allowance across findings, stops further semantic calls when usage is unknown, and clears only a supported finding's exact pending-verification message. Other gaps remain. `storage.assessments` saves immutable scoped audits with replay/conflict checks; reload revalidates bindings. Semantic judgments still need independent human grading in final evaluation. With a shared `RunBudget`, verifier calls reserve through the same allowance and audits record only their own delta; required-check completion, cancellation and recovery remain 2I–2J / Phase 3 work.

## 7. Evidence projection and explicit shared output (Phase 2E)

`build_packet` creates a random private key plus validated exact identifier configuration in the sealed policy-retrieval attempt, recording `evidence-view-v1-synthetic-only`. `security.evidence.masker_for_packet` requires the supported version and valid metadata before dispatch. HMAC placeholders are stable across reload of the same packet; no raw/token dictionary is exported. Configured exact identifiers plus email/US-phone patterns are projected recursively; ordinary financial fields stay unchanged. Unknown names/addresses remain Phase 3 scanner work, so the synthetic-only boundary remains.

Baseline projects its actual outbound claim, invoice, evidence payloads and retrieval gaps. Optional semantic assessment projects the assertion, facts, citations and complete already-scoped section context before calling its client (`policy-support-v2`). Location verification and saved canonical citations continue using original text. Quote restoration never globally unmasks model summaries.

`cli export-evidence --case-id ... --run-id ...` → `storage.exports.export_evidence` → scoped `load_packet` / `load_result` / `list_evidence` / `list_assessments` → remove private metadata and precise location fields → versioned projection → separate `SharedEvidenceExport` JSON. Unsupported legacy masking state fails closed. The database and private canonical result file are untouched. The source packet hash is lineage only, not a transformed-output seal; policy-source publication restrictions still apply.

## 8. Human lifecycle actions (Phase 2F)

`cli case-state --case-id ...` reads private CaseState. `cli review <action.json>` validates ReviewAction and calls `workflows.investigation.review_case`. In one transaction: check action replay fingerprint → require current AWAITING_REVIEW case/run/version → load same-run persisted result and check its version/outcome → append review history and save COMPLETED for accept/override or INVESTIGATING for a follow-up question → save the action response. Override requires reason/outcome; no other action may supply a final outcome. Identical replay returns its recorded snapshot, changed action-key reuse and stale new actions conflict. This trusted local path never dispatches tools or modifies the original result. Human-review resumption remains deferred until remaining budgets/recovery are integrated; initial-run dynamic choices are implemented in 2G.

## 9. Three-mode engine and evidence-dependent choices (Phase 2G)

`run_mode(mode, original_packet, client, ...)` → `engine.run_engine`. Baseline calls the sealed-only `run_baseline`. Fixed/dynamic require the exact saved original packet, matching run mode, initialized checks, untouched initial ledger and trusted structured ClaimInput. Declared source hash/policy/version mismatches fail before tools. The service supplies saved intake; direct benchmark callers own trusted weather context because private coordinates are excluded from the sealed model view.

Both nonbaseline modes call `fetch_wind` with structured location/time/timezone and explicit provenance mode → `record_tool_result` → WEATHER check revision. Missing weather is an information gap, never a fraud rule. Dynamic then examines explicit missing/omitted policy questions (not semantic-pending UNRESOLVED alone), material/incomplete arithmetic and unavailable weather. It records WorkflowDecision and selects only targeted `retrieve_questions(check_names=...)` or a saved clarification request; no gaps produce NO_FOLLOWUP. Selection is one finite pass, not an unrestricted/model-driven loop. Each missing policy check is retrieved at most once; no retries here.

Targeted retrieval preserves source/page/chunk mapping, appends only new chunks, records current queries/gaps via `record_check` and remains UNRESOLVED pending support criteria. Combined initial/new policy excerpts obey 12 unique chunks / 18K characters; omissions stay explicit. `run_recommendation` uses this run's ledger view/current questions and the original packet's masker/hash. Weather data/status/limitations enter the prompt without location provenance. Citation proposals resolve against the displayed run evidence. Result counters are the shared `RunBudget` snapshot (see section 10).

`storage.decisions` persists immutable ordered records separate from evidence, validating scope and referenced evidence on reload. The atomic review gate snapshots decision summaries in CaseState.plan; `export-evidence` includes masked `decisions`. CLI `investigate` aliases `baseline` with `--mode`; `--weather-mode REPLAYED` provides an offline path. Human review still makes no automatic calls or changes to the old saved recommendation.

## 10. Run budget enforcement (Phase 2H)
`investigate_case` builds one `workflows.budget.RunBudget` from Settings (`MAX_REPLANS`, `MAX_TOOL_ATTEMPTS`, `MAX_ACTIVE_SECONDS`, `MAX_TOKENS`) and reserves the two preparation attempts before `_packet` runs; a limit below 2 fails before any work. The same budget flows `run_mode` → `run_engine` → `_weather` / `_dynamic` / `_policy_followup` / `run_recommendation` → `validate_policy_result` / `assess_policy_finding`. Each tool reserves an attempt before dispatch; the dynamic pass reserves one replan only when it selects an action. `BudgetedClient` reserves output tokens (capped by the remaining allowance), passes `min(caller deadline, remaining active time)`, settles reported `total_tokens`, and treats missing usage or a transport exception as unknown, which blocks every later model call. A reply that arrives after expiry is charged but not returned. Every reservation publishes a counter checkpoint to the still-owned INVESTIGATING case without changing its version. `BudgetExceeded` produces `partial_result`: no findings, preserved arithmetic/weather/evidence, a stop reason, NEEDS_INFORMATION (or FLAGGED by M1) and the normal review gate. Output reservations are not a total-token ceiling; the result says so in `validation_errors`. Retries, cancellation and crash-safe reservations remain 2J / Phase 3.

## 11. Outcome validation, retries and cancellation (Phase 2I–2J)
`validate_policy_result` (all modes, called by `investigate_case`) appends one unresolved entry for every registry check that is not SATISFIED or was never recorded, then calls `decide_outcome`. A model READY with empty `unresolved_issues` therefore cannot pass open checks. When M1 fires, a trusted `rule-m1` INCONSISTENCY finding citing `ev_arith` lists stated vs expected amounts. In FIXED/DYNAMIC modes, a schema-invalid reply gets one correction call through the same `BudgetedClient`. The correction prompt carries only field paths and messages; baseline keeps one call. `_weather` retries once on TIMEOUT/ERROR if `RunBudget.can_reserve_tool()`; each attempt is recorded and the latest revision supersedes the failure. `cancel_case` moves the case to CANCELLED/USER_CANCELLED. The worker's next `RunBudget` checkpoint (before every dispatch, after a weather response, on model settlement) or its review gate then raises `Conflict`, so no further call, late evidence or result is saved.

## 12. Declarations and policy rules (Phase 2I, F-013)
`submit_claim(..., declarations)` saves a case-bound `PolicyDeclarations` row. `investigate_case` loads it into `build_packet`, which adds evidence `ev_decl` (kind DECLARATIONS) to the sealed packet for every mode. `initialize_checks` completes POLICY_PERIOD and POLICY_DEDUCTIBLE in code when the exact clause was retrieved and the declarations hold the fact (C5 also needs an amount). `rule_m2` compares the incident local date to the declared period (inclusive) and adds a `rule-m2` finding. Retrieval adds the rest of each selected section within the 12-chunk / 18K-character caps, so the checker sees whole clauses. In fixed/dynamic modes, `validate_policy_result` gets the run's client and the shared budget. Only COVERAGE / EXCLUSION / NO_EXCLUSION findings reach the checker; other policy findings get a location-only audit and are removed with a validation note (D-042). For EXCLUSION / NO_EXCLUSION the checker judges a fixed sentence from `CATEGORY_ASSERTIONS`, not the model summary (D-046). `_complete_semantic_checks` marks POLICY_COVERAGE / POLICY_EXCLUSIONS SATISFIED only from SUPPORTED COVERAGE / NO_EXCLUSION assessments whose citations cover every retrieved section. The registry re-verifies that a saved supported assessment exists. A SUPPORTED EXCLUSION assessment fires M3 only if the narrative also contains an `EXCLUSION_FACTS` term (D-047); otherwise a validation note records the block. Only NO_EXCLUSION findings count toward POLICY_EXCLUSIONS (D-044). The baseline passes no checker client, so its coverage/exclusion checks stay open.

## 13. Citation binding (`workflows.baseline._finding`, `security.evidence.resolve_quote`)
For each proposed citation: try the cited evidence ID first; `resolve_quote` undoes copied JSON escapes (`\n`, `\"`), drops PDF line-break hyphens in source and quote, collapses whitespace and requires one exact match (D-045, D-046). If that fails, the quote is tried against every policy excerpt in the run and rebound only when exactly one contains it; the move is recorded in validation errors. A bound citation's evidence ID is added to the finding's `evidence_ids` (D-041). The stored excerpt is always the raw source span.


## 14. Basic PII projection (Phase 3, F-014 local work)

`build_packet` supplies narrative, confirmed invoice descriptions, selected policy text and trusted exact coordinates to `make_masking_metadata`. `security.pii.detect_spans` discovers bounded contextual identities; metadata stays private inside the original preparation audit. `EvidenceMasker` uses the v2 rules plus stable configured values to mask model/export projections. It omits precise-location keys recursively, masks structured identity fields and checks projected leaves for detected residue before returning. Recommendation and semantic-verifier callers complete this check before dispatch; `export_evidence` uses it before returning a shared envelope. Failure has no raw fallback. Canonical SQLite/source/result text stays unchanged, and masked citation spans still map only to their exact original source. See `docs/PII.md` for limitations and v1 read/reprepare compatibility.

## 15. Injection screening and quarantine (Phase 3, F-015)

PDF `extract_draft` screens every extracted page before parsing invoice lines and saves sanitized codes in `InvoiceDraft.security_signals`. Investigation copies the current draft audit into sealed preparation provenance; a legacy unscreened draft produces UNSCREENED_PDF. `run_engine` screens the packet before post-preparation tools, checks the mode allowlist at each dispatch, and screens recorded weather before adaptive follow-ups. `run_recommendation` checks the complete scoped view again (including follow-up policy/questions) before PII projection and `evidence_message`. A flagged source returns `security_review_result`: no affected model call, SECURITY_REVIEW_REQUIRED, codes and unresolved manual handling, plus preserved deterministic M1/M2 behavior. Existing validation and the atomic review gate save it as AWAITING_REVIEW; export/restart retain signals. The semantic assessor screens source context/model assertions before choosing a client/reserving tokens and stays UNKNOWN when blocked. Correction prompts include only allowlisted contract paths and Pydantic error types; unknown keys are fixed markers. No source/model content becomes a dispatcher action or review approval. See `docs/INJECTION_DEFENSES.md` and `eval/injection/README.md`; full durable recovery and sanitized tracing remain pending.

## 16. Stress-tested transport and source validation (F-015, D-054)

`OpenAICompatibleClient.complete` disables redirects, streams a bounded response,
validates bounded text and rejects tool requests/unsafe metadata before returning a
reply. Recommendation/verifier also check replaceable-client content. Weather
validates live/cache/replay structures and finite aligned measurements before
aggregation, returns generic errors without source-prose echo, and disables
redirects. `screen` inspects both individual leaves and bounded ordered values;
PDF extraction additionally screens combined page context. Source key strings are
checked independently and cannot enter aggregate context or diagnostic paths.
See the separate 300-mutation report; encoded detection misses remain limitations.

## 17. Durable execution and explicit interruption recovery (F-016)

After pure local preparation, `investigate_case` transactionally claims the case, creates its sealed evidence/checks and stores the initial execution record/preparation receipts. It enters an `ExecutionSession` context and swaps to `DurableRunBudget`, preserving the original monotonic preparation clock. Every budget publication writes limits/counters/pending allowances plus a heartbeat; reservations insert PENDING calls before I/O. `BudgetedClient` binds the request hash/deadline, dispatches outside SQLite and atomically settles usage/private reply/receipt. The weather adapter returns outside a transaction; `tool_completion` then fences and commits its evidence/check/attempt links/counters/receipt together. Policy follow-up uses the same completion boundary for local reads. Managed storage writers check the worker context/fence/version; legacy fixture-only runs have no such record.

A validated candidate precedes the atomic result/review/lease closure. Known failures preserve observed active time and release/fence FAILED; cancellation charges the uncertain active interval once, invalidates ownership and marks pending attempts unknown. Expiry/takeover prevents old exception cleanup or late callbacks from overwriting newer state.

`recover_case` checks its canonical action replay, current scope/version/original budgets and lease expiry in one transaction; creates a new fence, retains unknown reservations/usage, charges conservative active time and preserves saved findings/evidence/checks. It rescreens security signals, adds gaps and enters the existing review gate without any model/source call. The action response commits with result/state/closure. `execution-state` omits private replies/owner; `recover` has no force option. Full behavior, migration and remaining scope: docs/RECOVERY.md. More-evidence dispatch and comprehensive exported traces remain separate work.

## 17. Human-authorized child execution (F-017)

`review_case` atomically saves REQUEST_MORE_EVIDENCE, remaining allowance and a QUEUED
ContinuationRecord. `resume_case` validates approval/version/hash/allowance, claims
one linked child, copies scoped evidence and inherited receipts, adds human context
and historical findings, reserves a replan and saves its lease/action. Fixed enum
checks choose only missing source queries using saved arguments; context prose cannot
choose tools. `run_recommendation` requires active saved approval for the continuation
view, then `validate_policy_result` reassesses semantic facts. `_review_gate` closes
result/execution/continuation atomically. Cancellation closes the request; explicit
recovery uses the same review gate without external replay. New prompts/exports learn
late supported PII with the root masking key; semantic audits bind human-context IDs
and hashes. See REVIEW_RESUME.md for CLI, migration and benchmark boundaries.


F-017 second stress pass: `create_execution` captures `source_input_hash` from the
validated private source row. `validate_allowance` checks it at approval/resume and
reconciles the immutable result, model usage/reservation receipts and counters.
Queue/resume also bind workflow mode. The new optional ExecutionRecord field keeps
legacy reads/recovery compatible; missing original binding blocks new continuation.
Corrupt resume receipt JSON produces a controlled conflict without dispatch.


## 18. Persistent sanitized trace (F-018 local)

Execution journal events invoke storage.traces.execution_trace inside the original
transaction. Durable reservations, bound dispatch, completions, unknown recovery/
cancellation and preparation/check snapshots append strict events. Managed check,
decision and assessment writers append code-only observations under their existing
fence checks. review_case appends HUMAN_REVIEW atomically with action/state/queue.
No-op replay adds no event. Payload IDs become keyed opaque refs before storage;
there is no prose/details channel. run_traces plus run_trace_heads commit together.
export_trace uses one bounded read snapshot, validates scope/order/chain/head and
summary accounting, and emits the standalone SharedTraceExport via export-trace CLI.
Unknown usage/cost and missing legacy history stay explicit. See TRACING.md.


F-018 second stress pass: create_execution stores the original trace-version marker;
RUN_STARTED signs numeric limits. append_trace authenticates typed original/tail
rows and the head before adding events. export_trace rejects missing native
history/marker and reconciles signed lifecycle/limits and pending reservations,
not only token/call totals. Genuine pre-trace legacy recovery stays partial.
A failed trace head write after a model reply rolls back the completion journal;
recovery marks its consumption unknown and never repeats the external call.


F-019/D-064: detector v3 screens common hyphenated URL commands and accepts old
v1/v2 sealed codes. run_recommendation supplies an exact ID catalog; _finding
rebinds an unknown declared ID only through its explicit unique exact quote in
current sources, otherwise rejects it. Verifier v9 validates a strict reply with
actual missing conditions or []; one managed placeholder-format correction may
use the same remaining budget, without echoing model content. Audit deltas include
both requests/usage; source/support checks and genuine uncertainty remain intact.
Trace metadata accepts current v10/v9 and previous prompt versions for readback.


## F-020 local API (Phase 4 Chunk 1)

CLI `serve` -> create_app(Settings, verified policy index, course/fake client
factory) -> lifespan JobRunner.start -> OS DB lock -> SQLite v4 migration ->
reconcile saved RUNNING receipts without I/O -> single worker loop.

HTTP requests -> LocalBoundary (host/origin/capacity/actual byte limits) -> typed
request + request-owned SQLite connection -> existing intake/review/recover/cancel
services. Upload ignores filename and uses store_upload's private file validation.
No HTTP route reads arbitrary file paths or returns model call response journals.

Start -> version/confirmed invoice/policy/action preflight + insert api_jobs in one
transaction -> 202 job/run refs -> wake worker -> claim QUEUED under transaction ->
pinned-config check -> investigate_case outside acceptance transaction -> existing
budget/evidence/trace/review gate -> terminal fenced job receipt -> close client.

Resume -> replay receipt or shared preflight_resume over saved human approval,
lineage, evidence and original allowance -> accepted child job -> worker rechecks
through resume_case -> immutable parent, cumulative child, new review gate.
Completed identical CLI resume imports a completed HTTP receipt without dispatch.

Poll -> scoped job/run summary (no raw command/key/owner), load_result or existing
exports under consistent snapshots. Restart: safe unclaimed queue may dispatch;
proven saved REVIEW result reconciles; other claimed work becomes INTERRUPTED.
Recover uses the existing expired-lease takeover, no HTTP clock/limit override.
Cancel changes case/continuation/jobs in one transaction; late completion cannot
revive a terminal job. Lifespan stop drains current bounded work and releases OS
ownership only after the worker actually stops. UI will call this boundary later.


## F-021 intake UI

GET / -> literal packaged index/CSS/ES modules -> GET /api/config and paged cases;
optional case fragment -> GET saved CaseDetail. Neither load nor reload dispatches
investigation. Four allowlisted resource responses add strict CSP/no-referrer.

Structured form -> pure exact-string/common validation -> POST /api/cases -> GET
saved detail -> read-only validated state. PDF form -> common/file validation ->
POST scoped upload (private bytes/opaque ID/hash) -> POST PDF-only claim -> GET
draft/artifact metadata -> editable invoice + source/page diagnostics -> explicit
review checkbox/note -> POST version/action-bound confirmation -> saved immutable
invoice, historical extraction and read-only current state. Edits reset the review
checkbox; server validation/CAS remain authoritative.

Errors keep in-page edits. Unknown create response -> freeze original attempted
payload -> explicit GET reconciliation -> adopt only a matching saved claim, or
unlock after proven absence/conflicting ownership. Unknown confirmation response
-> explicit same-payload/action retry -> existing core receipt, no duplicate
invoice/action. A new/load/example action asks before discarding dirty edits.
No claim data/attempts in browser persistent storage or unsafe HTML interpolation.
Test-only serve_faults.py can hide a post-commit response; the real app imports no
fault middleware. No progress/investigation/review UI controls in this chunk.


## Phase 4 progress and evidence (F-022)

Saved intake -> explicit view switch -> parallel scoped case/jobs/runs reads ->
selected run status/checks/result -> bounded serial refresh while active/visible.
GET case jobs returns independent active receipt before execution creation;
bookmarked case/run/job are validated together. No read dispatches or recovers.
Explicit finite-mode start -> durable API receipt -> poll saved job. Unknown reply
-> retain original request -> explicit identical retry. Explicit confirmed current
cancel -> version-bound cancellation -> retained unknown in-flight reservations.
Case/run changes abort/fence obsolete reads; stale results never replace the new
selection. Render recommendation/human record separately -> masked source cards
and explicit sanitized export downloads. No human review/resume control yet.
See PROGRESS_UI.md; six literal packaged assets, no private files mounted.


## Phase 4 human review/resume screen (F-023)

Current verified result -> draft decision/reviewer/acknowledgement -> inspect
case/version/run -> explicit POST reviews -> read saved case/continuation lineage.
Accept/reasoned override -> COMPLETED, immutable recommendation still visible.
Evidence request -> QUEUED approval only -> explicit context/acknowledgement ->
inspect -> POST resume -> saved child job -> existing scoped polling/result flow.
Reload reads saved approval/child; never creates another mutation. Unknown replies
-> explicit identical request retry; changed saved state -> reject stale draft.
Expired/failed execution -> inspect -> explicit POST recover -> review without
redispatch, preserving unknown usage. Existing cancel also closes queued approvals.
Review/continuation views use two more literal packaged modules (eight assets).


## F-024 isolated release check

Source-checkout command -> new ignored var/release-checks directory -> explicit
child-only offline environment -> real CLI/Uvicorn loopback startup -> actual HTTP
intake/start/export/review -> stop/restart same test DB -> explicit child resume ->
PDF confirmation/material mismatch/cancel/replay-miss checks -> finite report and
sanitized sample trace -> owned child cleanup in finally. Operator DB/.env and
frozen benchmark cases never enter this path. No production route/state change.

Release startup now waits for an owned post-bind readiness receipt before health
HTTP; each restart gets a fresh nonce. All gate requests bypass proxy environment
and reject redirects; collided ports fail without touching the existing service.


## F-025 evaluation protocol preparation

Pinned freeze/policy/dataset/code reads -> typed source inputs + separate grader
answers -> deterministic source/mode/repetition task IDs and shared-packet groups
-> fresh private var/evaluation draft -> exact current-source/artifact verification.
There is no model, source tool, DB, invoice confirmation or workflow dispatch in
this path. Partial declarations/PDFs remain blocked; quota and shared-packet
executor proof are required before later execution. See EVALUATION_PROTOCOL.md.

## F-026 development comparison path

Protocol prepare/verify -> runner dry-run (development only) -> confirmed structured
intake -> prepare_investigation once -> private authenticated sealed receipt ->
three independent SQLite backups -> investigate_case(shared_preparation=receipt).
Source/input/policy/signature bindings validate before execution and in the state
transition transaction. Each mode charges preparation and saves its own accounting,
checks, traces and human-review result. Runner checks exact stored packet identity
and unchanged intake; tasks/report retain blocked PDF and failure statuses. HTTP
continues independent preparation and cannot accept receipts. Blank declaration
dates travel UI -> typed null -> saved declarations -> unresolved period / no M2;
known deductible remains usable. No live/frozen execution is exposed by this runner.

## F-027 PDF review checkpoint path

Verified protocol -> label-free PDF input rows -> bounded real upload/extraction ->
private unconfirmed review workspace -> human PDF inspection and edited review.json
-> typed/hash/version checks -> product confirm_invoice plus evaluation audit insert
in one transaction -> restart-verifiable private status report. No model or workflow
entrypoint is called. Reference invoice answers never populate the template. Source,
draft, action, invoice or protocol drift rejects/invalidates status. The existing
runner continues to block PDF mode tasks until separate checkpoint integration.

F-027 stress refinement: pending claim/artifact/version cross-check -> transactional
status snapshot -> bounded atomic status export; duplicate concurrent confirmations
serialize through the existing SQLite write transaction, never duplicate invoices.

## F-028 verified PDF consumption

Runner input/task verification -> optional same-protocol review preflight ->
selected development PDF -> pending/missing BLOCKED or invalid FAILED -> confirmed
source opened read-only with pinned read snapshot -> bounded PDF byte copy and
SQLite backup -> verify copied input/audit/invoice -> shared packet preparation ->
three independent fake mode DBs -> private result and provenance report. Original
review DB remains untouched. No exported status JSON, reference invoice, old-build
rebind or model-authored input authorizes execution; held-out/live gates stay closed.

## F-029 results contract handoff

Future executor's approved frozen plan -> manifest before dispatch -> code-owned
terminal result records plus private typed results/masked evidence/sanitized traces
-> results validator (identity, provenance, task/packet/review agreement, hashes,
usage certainty and planned/missing accounting) -> future offline analysis/grading.
F-029 only implements the interface/validator/synthetic examples and handoff docs;
it does not create live exports, metrics, human ratings or execution approval.

## F-031 controlled comparison

Verified protocol + committed build + actual confirmed inputs -> offline frozen
plan/v1 manifest/explicit caps -> human approves exact plan hash -> validate config
and immutable snapshots -> atomically claim once -> prepare one packet per source
-> separate mode/repeat DBs -> reserve global allowance before each course request
-> engine human-review gate -> terminal journal status -> immutable v1 results plus
private results/masked evidence/sanitized traces. Unknown usage stops later requests;
failures/blocked/interrupted tasks remain in the plan. Export-only recovery fences
late replies and never dispatches. Real requests/frozen workflows are not run by
this implementation turn; tests use mocked transport and development inputs only.

## F-035 controlled continuation

Closed parent and approval -> validated final export and journal -> exact
unstarted task list and remaining reservations -> frozen continuation hash ->
operator approval -> claim once -> existing controlled dispatch -> combined export
with immutable parent artifacts and cumulative usage certainty.

## F-030 analysis flow

controlled.py export -> analyze.py grading-template (R1 all primary, R2 six-case
subset) -> humans fill CSVs -> analyze.py metrics BUNDLE PROTOCOL --grading ... ->
metrics.json/tables.md. metrics calls validate_bundle, then load_answers (protocol
self-hash, grading hash, exact source coverage), then per-cohort/mode blocks.

## F-032 picker flow

UI init -> GET /api/dev-cases (hide picker if empty) -> user picks -> GET
/api/dev-cases/{id} [+ invoice.pdf] -> newClaim/setClaim/setInvoice with fresh
DEV-NNN-xxxxxxxx ID -> user Save/Upload -> existing uploads -> /api/cases -> confirm.


### F-037 explicit invoice follow-up — 2026-11-30 (local only)

An observed DEV-009 automatic follow-up selected POLICY_EXCLUSIONS for a bill
question. Its child hit BUDGET_TOKENS_EXHAUSTED after policy proof reset, leaving
coverage and exclusions unresolved. This saved historical run is not changed.

The UI now requires an explicit subject. Invoice amounts sends the existing
singleton followup_checks=[ARITHMETIC], accepted only for a sealed MISMATCH.
This is a deterministic explanation of saved Decimal amounts: no model or source
calls, no new context/facts, no invoice amendment and no outcome upgrade. Existing
parent policy findings, statuses and audits carry into the child with original
assessment timestamps and usage, explicitly labelled inherited. The check registry
still validates the carried proofs; no proof gate is bypassed. Mixed arithmetic
and source plans are rejected. New facts require a separately approved context
reassessment, which retains the existing conservative policy-reset behavior.

Legacy AUTO receipts retain their old behavior. No schema fields or enum values
changed. Approval/resume, immutable parents, security screening, idempotency and
original cumulative limits remain. Partial budget results now retain code-proven
M1 findings; old partial records get accurate mismatch/budget-stop UI explanations.
Policy semantic reliability and gateway/model budget limits remain limitations.
No budget increase, new dependency, prompt tuning or benchmark rerun.

Verification so far: 78 focused tests passed. Isolated offline browser test on a
SQLite backup of DEV-009-feeb138a completed approval/resume/reload: all six statuses
retained as inherited, calculation 600/555/45, reported calls 4 and tokens 22466
unchanged; no paid calls. Original live database not modified by this test.
Full regression and release gate are recorded in F-037 after completion.

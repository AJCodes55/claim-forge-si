# Execution flow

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

`validate_policy_result` shares the remaining allowance across findings, stops further semantic calls when usage is unknown, and clears only a supported finding's exact pending-verification message. Other gaps remain. `storage.assessments` saves immutable scoped audits with replay/conflict checks; reload revalidates bindings. Semantic judgments still need independent human grading in final evaluation. Full token reservations, required-check completion, cancellation and recovery remain 2H–2J / Phase 3 work.

## 7. Evidence projection and explicit shared output (Phase 2E)

`build_packet` creates a random private key plus validated exact identifier configuration in the sealed policy-retrieval attempt, recording `evidence-view-v1-synthetic-only`. `security.evidence.masker_for_packet` requires the supported version and valid metadata before dispatch. HMAC placeholders are stable across reload of the same packet; no raw/token dictionary is exported. Configured exact identifiers plus email/US-phone patterns are projected recursively; ordinary financial fields stay unchanged. Unknown names/addresses remain Phase 3 scanner work, so the synthetic-only boundary remains.

Baseline projects its actual outbound claim, invoice, evidence payloads and retrieval gaps. Optional semantic assessment projects the assertion, facts, citations and complete already-scoped section context before calling its client (`policy-support-v2`). Location verification and saved canonical citations continue using original text. Quote restoration never globally unmasks model summaries.

`cli export-evidence --case-id ... --run-id ...` → `storage.exports.export_evidence` → scoped `load_packet` / `load_result` / `list_evidence` / `list_assessments` → remove private metadata and precise location fields → versioned projection → separate `SharedEvidenceExport` JSON. Unsupported legacy masking state fails closed. The database and private canonical result file are untouched. The source packet hash is lineage only, not a transformed-output seal; policy-source publication restrictions still apply.

## 8. Human lifecycle actions (Phase 2F)

`cli case-state --case-id ...` reads private CaseState. `cli review <action.json>` validates ReviewAction and calls `workflows.investigation.review_case`. In one transaction: check action replay fingerprint → require current AWAITING_REVIEW case/run/version → load same-run persisted result and check its version/outcome → append review history and save COMPLETED for accept/override or INVESTIGATING for a follow-up question → save the action response. Override requires reason/outcome; no other action may supply a final outcome. Identical replay returns its recorded snapshot, changed action-key reuse and stale new actions conflict. This trusted local path never dispatches tools or modifies the original result. Human-review resumption remains deferred until remaining budgets/recovery are integrated; initial-run dynamic choices are implemented in 2G.

## 9. Three-mode engine and evidence-dependent choices (Phase 2G)

`run_mode(mode, original_packet, client, ...)` → `engine.run_engine`. Baseline calls the sealed-only `run_baseline`. Fixed/dynamic require the exact saved original packet, matching run mode, initialized checks, untouched initial ledger and trusted structured ClaimInput. Declared source hash/policy/version mismatches fail before tools. The service supplies saved intake; direct benchmark callers own trusted weather context because private coordinates are excluded from the sealed model view.

Both nonbaseline modes call `fetch_wind` with structured location/time/timezone and explicit provenance mode → `record_tool_result` → WEATHER check revision. Missing weather is an information gap, never a fraud rule. Dynamic then examines explicit missing/omitted policy questions (not semantic-pending UNRESOLVED alone), material/incomplete arithmetic and unavailable weather. It records WorkflowDecision and selects only targeted `retrieve_questions(check_names=...)` or a saved clarification request; no gaps produce NO_FOLLOWUP. Selection is one finite pass, not an unrestricted/model-driven loop. Each missing policy check is retrieved at most once; no retries here.

Targeted retrieval preserves source/page/chunk mapping, appends only new chunks, records current queries/gaps via `record_check` and remains UNRESOLVED pending support criteria. Combined initial/new policy excerpts obey 12 unique chunks / 18K characters; omissions stay explicit. `run_recommendation` uses this run's ledger view/current questions and the original packet's masker/hash. Weather data/status/limitations enter the prompt without location provenance. Citation proposals resolve against the displayed run evidence. Result counters count preparation, core weather, actual targeted retrievals and one decision pass when actions occurred; global reservation/deadline guarantees remain 2H.

`storage.decisions` persists immutable ordered records separate from evidence, validating scope and referenced evidence on reload. The atomic review gate snapshots decision summaries in CaseState.plan; `export-evidence` includes masked `decisions`. CLI `investigate` aliases `baseline` with `--mode`; `--weather-mode REPLAYED` provides an offline path. Human review still makes no automatic calls or changes to the old saved recommendation.

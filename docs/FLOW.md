# Execution flow

How calls actually travel between files. Update the affected path whenever a change alters who calls what. Mark paths under active change with **[CHANGING: work file]**.

## 1. CLI baseline run (`uv run adjudicator baseline <claim.json>`)

1. `cli.main` parses args, builds `Settings()` from `.env`.
2. `ClaimInput.model_validate_json` (contracts/schemas.py): timezone/offset agreement, structured-vs-PDF exclusivity.
3. Policy chunks: `retrieval.policy.load_policy(Settings.policy_manifest_path)` validates the pinned PDF hash and page count, extracts page-local chunks, then `retrieval.questions.retrieve_questions` selects trusted coverage/exclusion/deductible/period queries. Synthetic sanitized claim facts only prioritize known exclusion topics; callers can request a trusted unresolved-check subset. Section scope is filtered before top-k. Questions retain at most two whole excerpts each, with 12 unique chunks / 18,000 characters across preparation; missing passages and budget omissions are explicit gaps. The packet records source hash, extraction version, query-to-chunk selections and original excerpts. An explicit `--chunks` JSON remains a fixture override with unverified-source provenance. Missing/corrupt sources and policy-version mismatches fail before model access.
4. `workflows/baseline.build_packet(claim, chunks, invoice=None)`
   - rejects unconfirmed PDF invoices and policy-version mismatches;
   - calls `tools/arithmetic.check_invoice` → `ArithmeticResult`;
   - builds `ev_arith` and `ev_pol_<chunk>` evidence, preserving arithmetic limitations and policy provenance in payloads; the full question audit stays in the policy attempt and is not duplicated into each model-visible excerpt; `claim_view` strips IDs and coordinates;
   - creates trusted per-packet masking metadata in the private policy preparation attempt; caller provenance cannot override it, and excerpt provenance omits it;
   - seals with SHA-256 (`_hash`). Existing packet serialization and old packet seals are unchanged.
5. `storage.db.connect(Settings.sqlite_path)` → `ledger.create_run` verifies the seal and preparation bindings, atomically saves `evidence_runs` lineage and immutable copies in `evidence_ledger`. Copied entries retain IDs but get the current case/run scope. `checks.initialize_checks` then seeds six scoped checks before model creation: completed arithmetic is SATISFIED unless unresolved, weather is PENDING, and policy checks are UNRESOLVED with their questions/evidence/gaps. Failure stops before model creation.
6. Client: `FakeModelClient` (`--fake-model`) or `_live_client` → `Settings.require_live_model` → `OpenAICompatibleClient`.
7. `run_mode(ONE_PASS_BASELINE, packet, client, ...)` → `run_baseline`
   - `verify_seal`; validate supported masking metadata and reject identifier/reference collisions; project claim/evidence/gaps through `security.evidence` without changing originals; parse recorded question selections; one `client.complete(SYSTEM_PROMPT, <evidence>…</evidence>)` using prompt `baseline-v4`;
   - parses `ModelRecommendation` (`_strip_fences`), drops findings citing unknown evidence IDs; policy citation proposals contain only evidence ID/excerpt, with identity derived from prepared evidence and flags left unverified; masked quotes resolve only through a unique span in that cited source, with malformed/ambiguous proposals dropped;
   - recorded retrieval gaps stay in unresolved issues and model context; `decide_outcome(packet.arithmetic, unresolved)` uses `is_material` (M1 > $1.00). Full registry-to-outcome enforcement remains Phase 2I.
8. `verification.service.validate_policy_result` loads the saved packet and run-scoped evidence, verifies policy citations against the loaded actual policy index, and saves separate support assessments. The baseline passes no semantic client: locations may verify but support stays UNKNOWN, so policy conclusions are removed from final findings and retained as audit/unresolved issues. Explicit fixture overrides have no actual index and cannot establish source verification. `ledger.save_result` then validates case/run/mode/packet hash/arithmetic, resolves every finding/citation evidence ID within that run, and requires an exact saved assessment for any claimed citation verification. It saves model interpretation separately as `result_json`; changed replay conflicts. Typed model failures are saved too. The connection closes, then the CLI writes its existing `InvestigationResult` JSON to `var/runs/<run_id>.json`. SQLite errors use a generic message without database internals.
9. After restart, `ledger.load_packet` verifies the original seal; `load_result`, `list_evidence` and `get_evidence` require case/run scope and validate saved records. Weather callers can use `record_tool_result` to append OK/NO_DATA/TIMEOUT/ERROR responses with provenance, limitations, errors and attempt timing; the baseline does not call weather.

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

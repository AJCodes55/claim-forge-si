# Claim Forge SI: Adjudicator (Project 2)

Local wind-damage roof-claim triage prototype. Requirements: [SRS.md](SRS.md). Build plan: [PLAN.md](PLAN.md). Source checks: [docs/source_validation.md](docs/source_validation.md). Labeling rules: [docs/labeling_guidelines.md](docs/labeling_guidelines.md). Project state and working agreements: [docs/HANDOVER.md](docs/HANDOVER.md) (start here), [CONSTRAINTS](docs/CONSTRAINTS.md), [ARCHITECTURE](docs/ARCHITECTURE.md), [FLOW](docs/FLOW.md), [DECISIONS](docs/DECISIONS.md), [ROLLBACK](docs/ROLLBACK.md), [work files](docs/work/README.md).

Labeled cases (`data/cases/`): `dev_cases.json` (12, second-labeled), `core_cases.json` (30, frozen 2026-11-10; hashes in `FREEZE.json`; evaluation harness only, never prompt tuning), `attack_cases.json` (15, each linked to a core parent). Blinded copies for the second labeler are in `data/cases/blind/`. Rebuild core/attack and their PDFs with `uv run python scripts/build_cases.py`; `uv run pytest tests/test_cases.py` checks every case.

## Setup

```bash
uv sync                      # pinned versions in uv.lock
cp .env.example .env         # paste your course key into COURSE_LLM_API_KEY (Portkey URL and gpt-5-nano are preset)
uv run pytest -q             # expected: all tests pass, no network or credentials needed
```

### Windows and macOS setup notes

- macOS/Linux: `uv sync --locked`, then `uv run pytest -q`.
- Windows, especially OneDrive folders: `uv sync --locked --link-mode copy`, then `uv run pytest -q`. Copy mode avoids OneDrive hardlink failures; do not delete an existing environment or personal configuration to troubleshoot blindly.
- `tzdata` is installed only on Windows; no `PYTHONTZPATH` or Codex-specific runtime is required. The dependency lock records the exact resolved version.
- PDF creation uses a protected current-user Windows ACL or POSIX `O_NOFOLLOW`/0600 as appropriate. Unix mode bits alone are not used as a Windows privacy test.
- `.gitattributes` preserves the exact bytes of frozen case JSON, weather fixtures and PDFs. Never regenerate freeze hashes merely to accommodate newline conversion.
- On Windows accounts without file-symlink privileges, two actual symlink-fixture tests are explicitly skipped; traversal, real directory-junction rejection, exclusive-create and native ACL tests still run. macOS verification needs a native run; Windows results do not certify macOS.
- Keep an existing `.env`; copy the example only when creating a new local live configuration. Tests need no key.

## Live model settings

`.env.example` sets `MAX_TOKENS=36000` and `COURSE_LLM_REASONING_EFFORT=low`. Existing `.env` files may still say `MAX_TOKENS=12000`; change it by hand. The recommendation and checker output caps are 8,000 tokens in code. Why: `docs/ARCHITECTURE.md` "Live model calibration" and D-040 to D-047.

`uv run python scripts/token_fit.py [--cases DEV-001,DEV-003] [--save-replies]` repeats the live measurement on the 12 development cases only (about 200k tokens). Output stays in `var/token-fit-*`.

## Tool and baseline commands

```bash
# Invoice arithmetic -> status CONSISTENT | MISMATCH | UNRESOLVED
uv run adjudicator arithmetic tests/fixtures/contracts/ClaimInput__structured_mismatch.json

# Weather adapter (LIVE | CACHED | REPLAYED); REPLAYED works offline with the committed fixture
uv run adjudicator weather-check --lat 32.78 --lon -96.8 --time 2024-05-28T17:00:00-05:00 --tz America/Chicago --mode REPLAYED

# Course model connectivity (needs .env)
uv run adjudicator model-check

# ONE_PASS_BASELINE; --fake-model runs offline and labels the result model_id "fake-model"
APP_PROFILE=test uv run adjudicator baseline tests/fixtures/contracts/ClaimInput__structured_mismatch.json --fake-model
# expected: triage_outcome FLAGGED_FOR_INVESTIGATION (arithmetic line L1), saved to var/runs/<run_id>.json
```

## PDF invoice intake (`src/adjudicator/ingestion/`)

Upload (`pdf.store_upload`, 10 MiB streamed limit, server SHA-256, private `var/uploads/`) → `intake.submit_claim` (draft, `AWAITING_INPUT_CONFIRMATION`) → `intake.confirm_invoice` (version-checked, idempotent by `action_id`) → `intake.investigation_inputs` (the only way into `build_packet`). Extraction reads only the line layout documented in `ingestion/pdf.py`; anything else becomes a gap the adjuster fills in with a discrepancy note. Behavior is defined by `tests/test_intake.py`.

Only synthetic, pre-sanitized inputs may be run until the Phase 3 PII sanitizer exists.

## Phase 2A policy retrieval

The baseline now retrieves from the approved policy in `configs/policy_manifest.json` by default. It checks the PDF hash/page count and claim policy/version, preserves page and section references, and selects bounded excerpts for dwelling coverage, exclusions, deductible and policy period. `--chunks <json>` is an explicit fixture override; its source is not verified.

`uv run pytest tests/test_retrieval.py tests/test_cli.py -q` checks extraction, relevant/missing passages, source validation and the CLI. Retrieval proves where text came from; semantic citation support and required-check enforcement remain later Phase 2 work. The baseline still makes one model call and no weather call.

## Phase 2B evidence ledger

Baseline runs now save their sealed packet and immutable source evidence to SQLite before calling the model, then save the validated result separately. `SQLITE_PATH` selects the database (default `var/adjudicator.sqlite3`); the private canonical `var/runs/<run_id>.json` output remains available. Typed model failures preserve the evidence and their saved result.

`storage.ledger` provides `create_run`, `append_evidence`, `record_tool_result`, `get_evidence`, `list_evidence`, `load_packet`, `save_result` and `load_result`. Every lookup requires case/run scope. Existing IDs are preserved across copied initial packets; identical writes replay and changed writes conflict. Weather recording preserves failed statuses and replay provenance but does not fetch weather.

Run `uv run pytest tests/test_ledger.py tests/test_cli.py tests/test_intake.py -q` for the offline persistence/restart checks. Resolved references prove existence within the run; semantic support, required-check completion and durable execution/review recovery remain later work.

## Phase 2C questions and required checks

`retrieval.questions.retrieve_questions` selects trusted coverage, exclusion, deductible and policy-period questions. Synthetic sanitized claim facts prioritize fixed exclusion topics; requested check-name subsets support unresolved policy questions. It logs query-to-chunk selections and explicit missing/budget gaps, keeping whole excerpts within two per question and 12 unique chunks / 18K characters overall. The baseline performs this work before sealing the common packet and makes one model call.

`storage.checks` provides `initialize_checks`, `get_check`, `list_checks`, `list_check_history` and `record_check`. All operations require case/run scope. Updates require `expected_revision`; identical historical replay preserves the latest state, changed replay/stale callbacks conflict, and successful recovery supersedes failed attempts. Arithmetic completion is separate from a material discrepancy. Policy checks remain UNRESOLVED until their complete criteria are implemented; a narrow support assessment does not complete them. Full outcome gating remains Phase 2I.

Run `uv run pytest tests/test_checks.py tests/test_questions.py tests/test_cli.py tests/test_contracts.py -q` for the offline checks. Recorded retrieval gaps remain visible as unresolved issues; current citation validation is described below.

## Phase 2D citations and support

The baseline now uses `baseline-v4`: model citation proposals contain only evidence ID and exact quote. Application code checks source identity, page/chunk/section and quote existence against both the actual policy index and the current run ledger. A location match does not establish semantic support.

`verification.policy.assess_policy_finding` optionally uses the configured course-model interface with explicit remaining token/time allowances and complete in-run section/exception context. Missing context, unavailable/invalid/late replies, missing conditions and unknown/over-budget usage yield UNKNOWN. Model support judgments remain fallible; independent human grading is still required in final evaluation.

`verification.service.validate_policy_result` persists immutable audits through `storage.assessments`, removes unsupported/unknown policy conclusions from final findings and records unresolved reasons. The baseline uses no extra semantic call, so it cannot claim semantic support. Saved assessments bind the assertion, source and corrected citation fields to the same run. Existing packet seals remain compatible; legacy unsupported policy READY results fail revalidation.

Run `uv run pytest tests/test_verification.py tests/test_assessments.py tests/test_policy_validation.py -q` for the offline citation/support checks. No live semantic accuracy is implied by fake-client tests.

## Phase 2E evidence views

Baseline and optional semantic-verifier requests use `evidence-view-v1-synthetic-only`. Trusted callers can pass exact PERSON, STREET_ADDRESS, CLAIM_ID, POLICY_ID, EMAIL and PHONE values to `build_packet(..., masking_identifiers=...)`; recognizable emails and US phone formats are also masked. Source case IDs are masked automatically. Names and addresses without trusted configuration are not detected: **only synthetic, pre-sanitized inputs are permitted until Phase 3**.

Canonical packets, SQLite evidence, citation quotes and result JSON remain private originals. Private per-packet reconstruction metadata stays in the sealed preparation audit. Masked model quotes resolve only to unique projected spans of the cited source. Old packet seals remain readable; unversioned/unsupported masking metadata cannot dispatch to a model or shared export and requires fresh preparation.

Create a separate transformed view for one stored run:

```bash
uv run adjudicator export-evidence --case-id <case-id> --run-id <run-id> > shared-evidence.json
```

This explicit `adjudicator-shared-evidence-v1` envelope masks result/evidence/assessment prose, omits private masking metadata and precise weather locations, and records masking/extraction versions. `source_packet_hash` identifies the private source; it does not seal the transformed contents. Fixed policy identity, chunk/page references and arithmetic remain usable. Policy excerpts are still private educational material; this command does not authorize publication.

## Phase 2F execution states and human review

`workflows.investigation.investigate_case` is the callable investigation service for a saved, VALIDATED intake case (baseline by default). It loads the confirmed invoice, prepares masked-model evidence, claims the expected case version, saves the run/checks, executes the baseline and validates its citations. The result and `AWAITING_REVIEW` state commit atomically. `InvestigationResult.case_version` identifies the INVESTIGATING version; the saved review gate is the next version. State, triage outcome and final human decision remain separate.

The baseline CLI now submits intake and delegates to this service. It refuses to overwrite an existing case ID. Use intake amendment APIs and a fresh run ID for a new investigation; already confirmed PDF cases enter through the callable service. Existing private result JSON and shared-export commands keep their formats.

```bash
uv run adjudicator case-state --case-id <case-id>
uv run adjudicator review review-action.json
```

`review-action.json` follows `contracts.schemas.ReviewAction`: case/run ID, current expected case version from `case-state`, unique action ID, reviewer ID, decision and timestamp. Only an explicit human accept or reasoned override enters COMPLETED. REQUEST_MORE_EVIDENCE requires a question and returns to INVESTIGATING without making calls or rewriting the saved result. Identical action replay returns the recorded response; changed payloads and stale new actions are rejected. These commands are a trusted local interface; authentication/UI comes later.

Typed model failures preserve a partial result at review. Unexpected execution failures enter FAILED and propagate the error; completed ledger evidence remains. A newer case version/run prevents late results from changing the case. Configured budgets are enforced before each tool/model dispatch (Phase 2H); a budget stop saves a partial result for review. The outcome reads the required-check registry, so any open check blocks READY (Phase 2I). `cancel_case` stops a running investigation and weather gets one retry (Phase 2J). Pass `--declarations decl.json` (a PolicyDeclarations record) to `investigate` to save declarations with the claim; without it the period and deductible checks stay unresolved. Human-review resumption and crash recovery are implemented in Phase 3; see the current review/resume documentation below.

## Phase 2G investigation modes

All modes use `workflows.engine.run_engine` through `run_mode` and the same recommendation, citation validation and persisted human review gate:

| Mode | Access after the shared sealed packet |
| --- | --- |
| ONE_PASS_BASELINE | One recommendation call; no additional tools |
| FIXED_SEQUENCE_CONTROL | One predefined structured incident-weather check, then recommendation |
| DYNAMIC_ADAPTIVE_WORKFLOW | Same weather core, then finite policy-retrieval or clarification choices from explicit gaps/contradictions |

Use the CLI alias with explicit offline weather for local checks:

```bash
uv run adjudicator investigate tests/fixtures/contracts/ClaimInput__structured_ready.json --mode DYNAMIC_ADAPTIVE_WORKFLOW --weather-mode REPLAYED --fake-model
```

`--fake-model` replaces only the model; weather follows `--weather-mode` or the existing WEATHER_MODE setting. The callable service defaults weather to REPLAYED. Each comparison run gets a separate run ID; `run_mode` accepts the same original packet for all three modes. Fixed/dynamic require a saved run, initialized checks and trusted validated ClaimInput for structured weather location/time.

Dynamic rules inspect missing passage questions, inconsistent/incomplete invoice arithmetic and unavailable weather. Semantic-pending UNRESOLVED status alone never triggers another retrieval. Policy queries/check names remain code-defined, every source/version is checked, and cumulative policy context stays within 12 chunks / 18K characters. Retrieval does not establish semantic support. No extra model planning call, tool retry, arbitrary tool arguments or automatic review resumption is introduced.

`storage.decisions.list_decisions` returns immutable case/run-scoped `WorkflowDecision` records with the evidence gap, selected allowlisted action and evidence references. The review-state plan summarizes these choices; masked shared exports add a `decisions` array. Original packets/seals/results remain canonical and private. Fixed/dynamic use a scoped ledger-backed recommendation view, with weather location provenance omitted. Phase 2H budget enforcement is in `workflows/budget.py`; Phase 2I owns full required-check/outcome rules.

## Phase 3 privacy and injection controls

Basic PII masking and its measured limits are in [docs/PII.md](docs/PII.md). Prompt-injection screening now checks extracted PDF pages, prepared sources, tool output and model-bound contexts. Flagged runs stop affected model dispatch and wait for human review; security signals do not establish claim fraud. Permission tests also run with detection disabled. Read [docs/INJECTION_DEFENSES.md](docs/INJECTION_DEFENSES.md) for behavior, legacy-PDF handling, retention and known misses. These controls still require synthetic-only use.

```bash
uv run pytest -q tests/test_injection.py
uv run python eval/injection/evaluate.py
```

The 34 synthetic development examples yield three misses and one false positive; results are not a live model attack-success rate. F-015 changes evidence framing/correction versions, and a new live dev quality measurement remains pending. Recovery and explicit review/resume are implemented below; full sanitized traces remain the next Phase 3 chunk.

## Phase 3 durable execution and recovery

Persisted investigation now saves original budgets, pending call reservations,
private reply checkpoints and fenced worker ownership. Interrupted work can be
recovered to human review without automatically repeating external calls:

```bash
uv run adjudicator execution-state --case-id CASE-ID --run-id RUN-ID
uv run adjudicator recover --case-id CASE-ID --run-id RUN-ID --expected-version 2 --action-id recover-001
```

Recovery requires an expired or released failed lease and the current case version;
there is no force option. Identical recovery requests return their saved response.
Unknown model usage stays unknown, and saved limits cannot reset. The status view
omits raw replies/owner tokens; canonical results and SQLite files remain private.
Read [docs/RECOVERY.md](docs/RECOVERY.md) for migration, accounting, commands, tests
and limitations. Explicit more-evidence execution is documented below; comprehensive shared traces
remain the next chunk. F-016 checkpoint: 854 passed, two existing Windows skips.

## Phase 3 actual review/resume

A saved REQUEST_MORE_EVIDENCE review now queues one explicit bounded continuation.
`uv run adjudicator resume resume.json --weather-mode REPLAYED` creates a linked
child using original remaining limits and scoped saved evidence. Completed sources
are retained; new human context is unverified and cannot change authoritative
invoices or tool permissions. Duplicate resume returns the saved result; interrupted
work uses recovery without replay. Child exports identify cumulative usage and
parent lineage separately from initial benchmark runs. See
[docs/REVIEW_RESUME.md](docs/REVIEW_RESUME.md) for request JSON, commands, privacy,
SQLite v2 migration and limitations. Sanitized tracing is implemented locally below; live course-model validation remains pending.


## Phase 3 sanitized trace export

```bash
uv run adjudicator export-trace --case-id CASE-ID --run-id RUN-ID > trace.json
```

The standalone event artifact contains opaque references, code-defined steps,
review/state changes, call/check/support events, versions, timing, usage and stop
reasons. It omits raw prompts/replies, human prose, credentials and coordinates.
Counters distinguish inherited history from local work; unavailable pricing/usage
and old missing history stay explicit. See [docs/TRACING.md](docs/TRACING.md) for
contracts, SQLite v3 migration, CLI, privacy and integration limits. Verification
is offline/synthetic; live course-managed gpt-5-nano validation remains pending.


### Phase 4 local API (F-020)

`uv run adjudicator serve --offline` starts the loopback HTTP API with an explicitly
labeled fake model and replayed weather; `uv run adjudicator serve` uses the local
course-model configuration. Use a separate offline SQLite database and read
[API startup, routes, migration and restart rules](docs/API.md) before running.
Investigations/resumes return 202 durable job references; polling, saved state,
review, recovery, cancellation and sanitized exports reuse the existing services.
The current local UI includes intake, progress/evidence and explicit human review/resume/recovery. Final comparative evaluation remains Phase 5.


### Claim intake UI (F-021, local checkpoint)

Open `http://127.0.0.1:8000/` after starting the server. Structured claims, optional
declarations, private PDF upload/extraction/explicit confirmation and saved-case
reload use the real API. No investigation starts on save or refresh. The screen
keeps edits on validation failures and reconciles interrupted save/confirmation
responses. See [intake UI startup and verification](docs/INTAKE_UI.md),
[progress/evidence](docs/PROGRESS_UI.md) and [human review/resume](docs/REVIEW_UI.md).


### Repeatable offline integration gate (F-024)

Run `uv run python scripts/check_local_release.py` from a checkout. It starts its
own loopback server on fresh ignored storage, uses no key/live weather, exercises
nine claim/PDF/review/restart/resume/failure groups and saves a report plus sanitized
trace sample. It never resets your working DB or runs frozen benchmark cases.
Read [clean-checkout startup, acceptance evidence and pending team checks](docs/RELEASE_READINESS.md).
A passing fake-model gate is not a live quality/security/cost result.


### Phase 5 protocol preparation (F-025)

`uv run python eval/comparison/protocol.py prepare` creates a private verified
**draft** with separate source inputs, grader answers and isolated three-mode task
plans. It cannot execute workflows or make model calls. [Protocol, counts and
executor prerequisites](docs/EVALUATION_PROTOCOL.md) explain the remaining shared
packet, missing-date declaration, PDF review and live-quota requirements.


Development comparison wiring: see [EVALUATION_RUNNER.md](docs/EVALUATION_RUNNER.md)
for fake-only dry runs, shared sealed preparation, partial declaration dates and
remaining gates before actual evaluation.

For a first app walkthrough, start with [DEV-009 and the test-case guide](docs/TEST_CASE_WALKTHROUGH.md).
It explains the 12 development scenarios, held-out evaluation counts, what a
completed workflow means, and the limits of the evidence behind the results.

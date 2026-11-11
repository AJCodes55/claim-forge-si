# Claim Forge SI: Adjudicator (Project 2)

Local wind-damage roof-claim triage prototype. Requirements: [SRS.md](SRS.md). Build plan: [PLAN.md](PLAN.md). Source checks: [docs/source_validation.md](docs/source_validation.md). Labeling rules: [docs/labeling_guidelines.md](docs/labeling_guidelines.md). Project state and working agreements: [docs/HANDOVER.md](docs/HANDOVER.md) (start here), [CONSTRAINTS](docs/CONSTRAINTS.md), [ARCHITECTURE](docs/ARCHITECTURE.md), [FLOW](docs/FLOW.md), [DECISIONS](docs/DECISIONS.md), [ROLLBACK](docs/ROLLBACK.md), [work files](docs/work/README.md).

Labeled cases (`data/cases/`): `dev_cases.json` (12, second-labeled), `core_cases.json` (30, frozen 2026-11-10; hashes in `FREEZE.json`; evaluation harness only, never prompt tuning), `attack_cases.json` (15, each linked to a core parent). Blinded copies for the second labeler are in `data/cases/blind/`. Rebuild core/attack and their PDFs with `uv run python scripts/build_cases.py`; `uv run pytest tests/test_cases.py` checks every case.

## Setup

```bash
uv sync                      # pinned versions in uv.lock
cp .env.example .env         # paste your course key into COURSE_LLM_API_KEY (Portkey URL and gpt-5-nano are preset)
uv run pytest -q             # expected: all tests pass, no network or credentials needed
```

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

Baseline runs now save their sealed packet and immutable source evidence to SQLite before calling the model, then save the validated result separately. `SQLITE_PATH` selects the database (default `var/adjudicator.sqlite3`); the existing `var/runs/<run_id>.json` export remains available. Typed model failures preserve the evidence and their saved result.

`storage.ledger` provides `create_run`, `append_evidence`, `record_tool_result`, `get_evidence`, `list_evidence`, `load_packet`, `save_result` and `load_result`. Every lookup requires case/run scope. Existing IDs are preserved across copied initial packets; identical writes replay and changed writes conflict. Weather recording preserves failed statuses and replay provenance but does not fetch weather.

Run `uv run pytest tests/test_ledger.py tests/test_cli.py tests/test_intake.py -q` for the offline persistence/restart checks. Resolved references prove existence within the run; semantic support, required-check completion and durable execution/review recovery remain later work.

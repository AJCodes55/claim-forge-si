# F-006: Phase 2C targeted retrieval and required checks

Status: DONE · Owner: Codex · Started: 2026-11-11 · Rollback point: `4dc2894`
Plan reference: PLAN 2C; SRS FR03, FR06, FR09, FR15 and FR17 (tracking portion)

## Scope
Derive bounded policy questions from trusted check topics and the synthetic sanitized claim view; log selections and explicit gaps in the sealed preparation packet. Persist a case/run-scoped required-check registry with evidence references, revisions, attempt replay and supersession history. Initialize the baseline registry before its one model call; no post-packet retrieval or weather calls. Policy availability is not semantic support: policy checks remain unresolved until Phase 2D. No adaptive engine, budgets, full triage gating or Phase 3 recovery/PII work.

## Steps
1. [x] Add compatible check/retrieval records and fixtures, including POLICY_PERIOD.
2. [x] Test and implement trusted question selection, source scope, caps and missing passages.
3. [x] Test and implement persistent registry, scoped evidence, replay, recovery and stale-update protection.
4. [x] Integrate the shared initial packet and baseline preparation; preserve old packet seals and fixture overrides.
5. [x] Review, verify, update project notes and commit/push.

## Tried
- Contract tests first failed on missing question records and the absent POLICY_PERIOD check (3 RED failures), then passed. New CLI tests reproduced absent registry initialization and a policy retrieval gap incorrectly yielding READY (2 RED failures). Retrieval and registry tests first failed on their missing modules.
- Kept six trusted default questions; claim facts prioritize exclusion topics rather than copying narrative text. Requested check-name subsets support targeted unresolved questions. Filtering before top-k avoids liability/incidental period mentions taking the property-period slots.
- Kept existing contracts/packet fields unchanged. New records are separate types, and POLICY_PERIOD broadens the accepted names. Full selections live in the sealed attempt; per-excerpt model payloads omit that repeated audit. Existing saved packet seals remain valid.
- A regression test exposed generic arithmetic notes hiding an unresolved tax reason. Initialization now retains the actual tax/other unresolved messages.
- Policy checks cannot be marked SATISFIED through this API until Phase 2D supplies semantic verification; finding a passage is availability only.

## Verification
- Before edits: **322 passed**. Final `uv run pytest -q` (offline/no sync, bytecode/cache writes disabled): **363 passed**. Adds 18 registry tests, 14 question tests, 2 CLI tests, 3 contract checks and 4 shared fixtures.
- Tests cover six-check initialization/restart, correct source/question bindings, scoped references, explicit gaps, immutable attempt replay, stale/competing revision rejection, failure→success supersession, late failure callbacks, atomic initialization and conservative legacy-packet initialization.
- Retrieval checks cover trusted queries and exclusion priority, requested subsets, Section I filtering before top-k, source/version mismatch, exact character/count caps, whole-excerpt deduplication and missing vs omitted-context gaps. Default source: 6 questions, 9 unique excerpts, 9,128 characters, pages 3/8/9/10/12/15.
- A fresh offline CLI process using `SQLITE_PATH=var/phase2c-smoke.sqlite3` returned FLAGGED_FOR_INVESTIGATION (synthetic arithmetic mismatch), prompt `baseline-v2`, then a separate process reloaded 6 checks and 6 question records with a SQLite result identical to the JSON export. Arithmetic SATISFIED; weather PENDING; coverage/exclusions/deductible/period UNRESOLVED pending semantic verification. No post-packet tools were added.
- The actual saved Phase 2A DEV-001 packet still verifies/loads unchanged and initializes a conservative registry without question mappings. No live calls, frozen workflows, dataset edits, new dependencies or lockfile changes.
- Standard-library `trace` on the targeted suite: **76 passed**; registry 123/129 executable lines (**95.3%**), questions 59/60 (**98.3%**), CLI 82/97 (**84.5%**), contracts 316/324 (**97.5%**). These are module statement-execution figures, not branch or whole-project coverage.
- Code, Python, database and security reviews: approved; no unresolved findings. `python -m pip_audit` attempted but unavailable (`No module named pip_audit`).

## Reproduce

```bash
uv run pytest tests/test_checks.py tests/test_questions.py tests/test_cli.py tests/test_contracts.py -q
APP_PROFILE=test SQLITE_PATH=var/phase2c-smoke.sqlite3 uv run adjudicator baseline tests/fixtures/contracts/ClaimInput__structured_mismatch.json --fake-model
```

Expected: 76 targeted tests pass; CLI exports its result JSON and persists the sealed question audit and six required checks in the configured SQLite database. Use its returned case/run IDs with `list_checks`; use `get_check(..., name="WEATHER")` for the current revision and `list_check_history` for prior attempts. `record_check` requires the current revision and a new attempt ID; replay does not reset current state.

## Pick-up notes
Next is 2D citation location and semantic support verification. Registry state must not claim support merely because retrieval returned text.

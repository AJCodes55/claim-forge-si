# F-005: Phase 2B persistent evidence ledger

Status: DONE · Owner: Codex · Started: 2026-11-11 · Rollback point: `2e4cfb9`
Plan reference: PLAN 2B and shared-packet isolation; SRS FR03, FR06, FR09, FR15 (ledger portion)

## Scope
Persist the sealed initial packet, immutable case/run-scoped evidence, tool responses and a separately validated result in SQLite. Preserve preparation lineage and existing evidence IDs when copying evidence into a run. CLI baseline keeps its JSON output and writes the ledger before model dispatch. Resolve saved finding/citation references after restart. No semantic support verification (2D), adaptive execution (2F–2J), PII scanner, or durable I/O reservations (Phase 3).

## Steps
1. [x] Add additive ledger tables and narrow append/read/save APIs using existing SQLite transactions.
2. [x] Test restart, cross-run access, immutable replay/conflicts, atomic seeding and result-reference bindings.
3. [x] Preserve source provenance in the existing payload/limitations fields, with shared fixtures; keep contracts and old packet seals compatible.
4. [x] Wire CLI persistence before the model and after its result; test successful and failed model results offline.
5. [x] Review, verify coverage, update handoff/architecture/flow and commit/push.

## Tried
- New CLI tests first failed on missing ledger storage, missing pre-model database setup and absent arithmetic limitations (4 RED failures); ledger tests first failed on the missing module.
- Avoided adding a default field to EvidenceEntry: it would change old packet serialization and break the existing order-sensitive seal. Metadata fits the existing payload/limitations fields; schema 2.3.0 is unchanged.
- Tests exposed canonical sorting of packet JSON breaking seals, duplicate policy-chunk references hiding an omitted chunk, mismatched source references and altered result arithmetic. Fixed those bindings without adding semantic support claims.
- A SQL trigger forces a seed-insertion failure; the transaction leaves no partial run or evidence. Changed evidence/results conflict instead of overwriting; identical writes replay.

## Verification
- Baseline before edits: **298 passed**. Final `uv run pytest -q` (offline, no sync, bytecode/cache writes disabled): **322 passed**. Adds 18 ledger tests, 4 CLI/metadata tests and 2 shared EvidenceEntry fixtures.
- Tests verify close/reopen resolution, stable IDs in isolated runs, wrong-case/run rejection, atomic seeding, immutable replay/conflicts, source/chunk bindings, packet hash/mode/arithmetic bindings, scoped finding/citation references and corrupted saved scope. Existing intake tests pass with the additive schema.
- Weather recording tests cover OK, NO_DATA and TIMEOUT, including REPLAYED provenance, source version, error, attempt identity, timing and limitations. Failed attempts without an evidence ID get a deterministic ID derived from attempt identity. This helper does not dispatch weather.
- CLI integration persists evidence before model creation and separately saves typed success/failure results; database failure prevents model dispatch and prints no internal path/error detail. Existing JSON exports remain unchanged.
- A fresh-process offline CLI smoke run using `SQLITE_PATH=var/phase2b-smoke.sqlite3`, then a separate reload process, produced FLAGGED_FOR_INVESTIGATION, 10 resolvable entries and a SQLite result identical to the JSON export. The existing saved Phase 2A DEV-001 packet also passed seal verification and ledger registration unchanged. No new live calls, core/attack workflows or frozen-file edits.
- Standard-library `trace` over ledger/CLI/intake tests: **52 passed**, ledger 149/156 executable lines (**95.5%**), CLI 76/91 (**83.5%**), database helper 21/22 (**95.5%**). These are module statement-execution figures, not branch or whole-project coverage.
- Code, Python, database and security reviews: approved, no unresolved findings. Dependency audit attempted (`python -m pip_audit`); unavailable (`No module named pip_audit`). No dependencies or lockfile changed.

## Reproduce

```bash
uv run pytest tests/test_ledger.py tests/test_cli.py tests/test_intake.py -q
APP_PROFILE=test SQLITE_PATH=var/phase2b-smoke.sqlite3 uv run adjudicator baseline tests/fixtures/contracts/ClaimInput__structured_mismatch.json --fake-model
```

Expected: 52 tests pass; the CLI returns FLAGGED_FOR_INVESTIGATION, saves its JSON under `var/runs/` and stores the packet, 10 source entries and result in the configured SQLite database. Use the returned case/run IDs with `load_packet`, `load_result`, `list_evidence` and `get_evidence`; each requires both IDs.

## Pick-up notes
Next is 2C required-check registry and targeted retrieval, then 2D semantic citation support. A resolved evidence ID proves scope/existence, not truth or policy support.

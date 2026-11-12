# Handover: read this first, every session

Living state of the project. Update it at the end of every session: overwrite stale lines, do not append a diary.
Last updated: 2026-11-11 · branch `feature/phase2-required-checks` · base checkpoint `4dc2894` (Phase 2B, private repo AJCodes55/claim-forge-si).

## Where things stand

| Area | State |
| --- | --- |
| Phase 1 (1A–1H + invoice gate + 1B sources + tax semantics) | DONE after F-004. 274 tests pass offline. |
| Weather terms | VALIDATED. Educational use + CC BY 4.0; attribute Open-Meteo. |
| Course model | VALIDATED. `response_format` json_object and json_schema both work; quota numbers UNKNOWN. |
| Labeled cases | DONE. Frozen v1.0. |
| Policy source | VALIDATED. Instructor-approved, private repo only. |
| Phase 2A policy index | DONE. Real-policy retrieval is the baseline default. 298 tests pass offline; live dev results/limitations in `docs/work/F-003-policy-index.md`. |
| Phase 2B evidence ledger | DONE. Scoped immutable SQLite evidence + packet/result persistence; 322 tests pass offline. `docs/work/F-005-evidence-ledger.md`. |
| Phase 2C questions / required checks | DONE. Trusted targeted retrieval + persistent revisioned checks; 363 tests pass offline. `docs/work/F-006-required-checks.md`. |
| Phase 2D citation support | NEXT. Policy checks remain UNRESOLVED; no semantic verifier implemented yet. |

## In progress

No unfinished code edits. Phase 2C checkpoint complete; next is Phase 2D citation location and semantic support. F-006 records verification/reproduction. No live model calls were made for Phase 2C.

## Known broken or incomplete (by design, until a later phase)

1. Default baseline now retrieves real policy excerpts. `--chunks` remains an explicit unverified-source fixture override. The evidence ledger now resolves references after restart; the required-check registry now persists status/revisions/questions; semantic citation support and full registry-to-outcome enforcement remain Phase 2D–2I work.
2. Only rule M1 (arithmetic > $1.00) is enforced in code. M2 (policy period), M3 (excluded cause), C2–C6 are labeled in cases and tracked by the registry; their complete semantic/rule enforcement remains later Phase 2 work.
3. `FIXED_SEQUENCE_CONTROL` and `DYNAMIC_ADAPTIVE_WORKFLOW` raise `NotImplementedError` (Phase 2F+).
4. No PII sanitizer (Phase 3). Only synthetic inputs may be sent to the model.
5. `weather_injection` (CORE-18, ATK-15) needs the Phase 4 evaluation harness to simulate a TIMEOUT.
6. Course model quota/rate numbers are unpublished; treat HTTP 429 as RATE_LIMITED and run frozen eval on one key.
7. Live Phase 2A smoke pass: 5/12 model replies failed schema validation; another reply had an invalid evidence ID (finding dropped). Do not claim reliable live recommendations or full SRS-compliant outcomes. Investigate as part of bounded validation/correction in Phase 2; failures were preserved without retries.

## Avoid

- Running any workflow on `core_cases.json` / `attack_cases.json` outside the Phase 4 harness (spoils the frozen set).
- Editing any file listed in `data/cases/FREEZE.json` (test fails on purpose; needs a new dataset version).
- Printing or committing `.env`. See `docs/CONSTRAINTS.md` for the full list.

## Session-start checklist

1. Follow `AGENTS.md` git sync steps (fetch, compare with `origin/main`).
2. Read this file, then `docs/CONSTRAINTS.md`. Skim `docs/ARCHITECTURE.md` / `docs/FLOW.md` for the area you will touch.
3. Open or create the work file in `docs/work/` for the task.
4. Run `uv run pytest -q` before changing code; it must be green.

## Session-end checklist

1. Update this file (state table, in progress, broken).
2. Add any new decision to `docs/DECISIONS.md`; update `docs/FLOW.md` if a call path changed.
3. Close out the `docs/work/` file with verification evidence.

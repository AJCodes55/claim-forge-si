# Rollback plan

How to undo a change that broke something. Prefer `git revert` (adds a new commit, safe on pushed history) over reset. Never force-push.

## Known-good checkpoints

| Commit | What it is | Verified by |
| --- | --- | --- |
| `8f0b5d7` | Merged Phase 3 injection/PII checkpoint before durable-recovery migration | 791 offline tests pass; new SQLite v1 migration is additive, older binaries do not understand new stops |
| `3e94ca3` | Phase 2F lifecycle before 2G shared-mode engine | 501 tests pass |
| `0d26426` | Phase 2E evidence projection before 2F lifecycle integration | 461 tests pass |
| `c1df1f3` | Phase 2D citation verification before 2E evidence projection | 424 tests pass |
| `c84e62f` | Merged Phase 2A–2C checkpoint (base of phase2-completion) | 363 tests pass |
| `4dc2894` | Phase 2B scoped SQLite evidence/result persistence | 322 tests pass |
| `2e4cfb9` | Phase 2A fixed policy extraction/retrieval and CLI default | 298 tests pass |
| `0ae5cef` | Phase 1 closeout (weather terms, model capabilities, missing tax semantics) | 274 tests pass |
| `08c23f5` | Phase 1 complete + frozen dataset v1.0, merged with GitHub initial commit | 274 tests pass |
| `43f23cb` | Freeze of core/attack sets v1.0 | `test_frozen_files_unchanged` |
| `27ae714` | Phase 1 code complete, before labeled cases | 95 tests pass |

Add a row whenever a phase or risky feature lands green.

## Before a risky change

1. Confirm the tree is clean: `git status -sb`.
2. Note the current commit in the work file: `git rev-parse --short HEAD`.
3. Work on a branch for multi-file changes: `git switch -c feature/<name>`.

## Undo recipes

| Situation | Command |
| --- | --- |
| Uncommitted edits to one file, discard them (destructive: confirm first) | `git restore <file>` |
| Restore one file from a known-good commit | `git restore --source <commit> -- <file>` |
| Undo a pushed commit | `git revert <commit>` then `git push` |
| Undo a merge commit | `git revert -m 1 <merge-commit>` |
| Abandon a feature branch | `git switch main` (branch stays; delete only with permission) |
| Dependency change broke the env | `git restore --source <commit> -- pyproject.toml uv.lock && uv sync` |

## After any rollback, re-check

1. `uv sync` (if `pyproject.toml`/`uv.lock` changed).
2. `uv run pytest -q`: all green, including `test_frozen_files_unchanged`.
3. `uv run adjudicator baseline tests/fixtures/contracts/ClaimInput__structured_mismatch.json --chunks tests/fixtures/policy_chunks_synthetic.json --fake-model` → FLAGGED_FOR_INVESTIGATION.
4. Update `docs/HANDOVER.md` and the work file with what was rolled back and why.

## Special cases

- **Frozen dataset files:** restoring them from `43f23cb` must make `test_frozen_files_unchanged` pass again; never "fix" the test instead.
- **Schema changes:** roll back `contracts/schemas.py` together with `tests/fixtures/contracts/` and any stored `var/` data written with the new schema (delete `var/` dev data only after confirming it is disposable).
- **A leaked secret:** reverting is not enough; rotate the key first, then remove it from history with explicit permission.

## F-017 review/resume rollback

Known-good code before F-017: `fa15caf` (PR #7). SQLite is now v2 and old v1
code intentionally rejects it. Restore a corresponding private pre-migration DB
backup when reverting code, or use a separate disposable test DB. Do not strip
tables/change the version stamp on a live database. User approval is required for
any actual rollback/deletion; this entry records a recovery path only.


## F-018 sanitized trace rollback

Known-good code before F-018: 490eee1 (merged PR #8). SQLite upgrades to v3.
Before opening a working DB keep its private pre-v3 backup. Rolling code back
requires that matching backup or a separate disposable DB; never drop trace
tables/change the version stamp to force a live DB into old code. This records
a rollback path only; no database deletion or rollback has been performed.


## F-020 API/queue rollback

Known-good code before F-020: 33be004 (merged PR #10). SQLite upgrades to v4 by
adding API job receipts/index only. Before opening a working v3 DB, stop writers
and make a private consistent backup with SQLite's backup API; a lone DB-file copy
can omit WAL contents. Only isolated test DBs were opened during implementation.
Reverting code requires that pre-v4 backup or a separate disposable database.
Do not drop tables or rewrite version stamps. No rollback/deletion is authorized
or performed by this documentation entry.


## F-021 intake UI rollback

Known-good base: dad06b0 (merged API PR #11). F-021 adds packaged UI resources,
four literal routes and optional CaseDetail artifact metadata; no database schema
or existing claim/invoice migration changes. Reverting this feature removes the
screen while preserving API/CLI and saved cases at SQLite v4. This is a recovery
note only, not authorization for rollback/deletion of files or databases.


## F-022 progress/evidence rollback

Known-good base: 5d0ebde (merged intake PR #12). New UI modules/literal asset routes,
case job discovery and optional public receipt/status projections only; SQLite v4
and private saved data remain unchanged. Reverting this feature restores intake
plus API/CLI functionality. No rollback/deletion is authorized or performed.


## F-023 review/resume UI rollback

Known-good base: efd1c2a (merged PR #13). Only UI modules, literal routes and shared
UI session are extended; existing API/service and SQLite v4 data remain unchanged.
Reverting restores progress/intake screens plus CLI/HTTP review/resume/recovery.
This note authorizes no rollback, deletion or data rewrite.


## F-024 integration gate rollback

Known-good base: a2f1540 (merged review UI PR #14). Only source-checkout QA scripts,
tests and release documentation change. No app behavior, dependency or SQLite
migration; reverting these files preserves saved case data. No reset/delete or
rollback command is authorized by this record.


## F-025 protocol preparation rollback

Known-good base: cd6b57e (merged integration PR #15). Only source-checkout protocol
utility, tests and documentation change. No product/dependency/DB/frozen input
changes; drafts are private ignored artifacts. Reverting does not require rewriting
case data. This note authorizes no rollback, deletion or dataset freeze change.

## F-026 runner and partial-date rollback

Known-good base: f63ffa9 (merged protocol PR #16). No dependency or SQLite migration.
Existing complete-date records are unchanged. Older code cannot deserialize newly
authored nullable-date declarations: use isolated DBs or a consistent pre-change
backup (including WAL state), not code-only rollback against new partial records.
Prepared receipts are ephemeral/process-bound; never rebuild and replay uncertain
runs on restart. Existing saved execution retains durable accounting/recovery.
Only isolated development/QA databases were opened. This note authorizes no reset,
rollback, deletion, dataset modification or publication of private artifacts.

## F-027 PDF review tooling rollback

Known-good base: 0f11847 (merged PR #17). Source-checkout helper/protocol metadata,
tests and docs only; no product/dependency/contract/SQLite migration. Only newly
created private evaluation review DBs get the evaluation_pdf_reviews audit table.
Preserve those DBs/receipts for lineage; do not rewrite/drop them to mimic old code.
Changing helper/protocol/build invalidates automatic use of earlier pinned drafts;
no automatic re-confirm/rebind/replay is authorized. This note permits no rollback,
deletion, frozen-source change, human attestation or model/workflow execution.

## F-028 reviewed PDF runner rollback

Known-good base: 9db7a2c (merged PR #18). Only private source-checkout evaluation
helpers, tests/docs change; no app migration/dependencies. Review source DBs are
read-only during copy, and comparison state lives in new private directories.
Preserve their lineage; never overwrite/delete/rebind prior review records or
replay uncertain mode calls. Code/build changes invalidate old protocol-bound
workspaces. No rollback, deletion, frozen-data edit or live execution is authorized
by this entry.

## F-029 results contract rollback

Known-good base: 36969d4 (merged PR #19). Additive offline evaluation modules,
synthetic examples/generated schemas, focused tests and documentation; no app
behavior, dependency or DB migration. Do not reinterpret future v1 exports under
an incompatible contract; version coordinated interface changes explicitly. Example
bytes have narrow .gitattributes protection because their hashes are exact. Existing
frozen sources remain unchanged. No rollback/deletion/execution is authorized here.

## F-031 controlled executor rollback

Known-good base: d7d97bc (merged PR #20). New source-checkout executor, separate
private session journal and context-local replay controls; no dependency or app
SQLite migration. New code/source hashes invalidate earlier draft protocols/plans.
Retain the original evaluated build and private input/session/artifact lineage for
export-only recovery; do not reset/delete a consumed journal or replay its calls.
Protocol preparation remains non-executing; operator review/approval is still
required. No rollback/deletion, human attestation or actual live/frozen workflow
execution is authorized by this note.

## F-030 evaluation analysis rollback

Rollback point 16b54cc. F-030 only adds eval/analysis/, its test and docs; no app,
schema, DB or dependency change. Reverting the branch commit removes it cleanly.
Analysis outputs and grading sheets live in ignored var/ and are never deleted by rollback.

## F-032 development-case picker rollback

Rollback point e4c1164 (merged PR #22). Adds three read-only GET routes, one small
module and UI controls; no schema, DB or dependency change. Revert the commit.

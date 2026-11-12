# F-009: Phase 2F explicit execution states and saved review gate

Status: DONE (local commit only) · Owner: Codex · Started: 2026-11-12 · Rollback point: `0d26426`
Plan reference: PLAN 2F; SRS FR09/FR10 and lifecycle (bounded local path)

## Working agreement
Keep `feature/phase2-completion` active through Phase 2. Commit locally; do not push. Preserve the untracked IDE workspace file.

## Scope
Reuse CaseState/intake storage and existing contracts. Explicit application transition allowlist, confirmed-input-only callable baseline investigation, persisted evidence/result before review, human-only completion/override/follow-up action, optimistic case/run/version guards. Keep canonical packet/result compatibility and masking boundaries. No adaptive modes, new dependencies, guaranteed budget accounting, mid-call cancellation or crash recovery; those remain later phases.

## Steps
1. [x] Test allowed/rejected transitions and intake integration.
2. [x] Implement callable investigation with persisted case/run/result gate and failure handling.
3. [x] Wire CLI to the service; provide explicit local human review path.
4. [x] Verify source/version/concurrency guards, private export compatibility and offline process flow.
5. [x] Review, update docs and commit locally.

## Tried
- Reused CaseState, ReviewAction, cases/actions tables and confirmed-invoice intake APIs; no contract fields, schema versions or dependencies changed.
- Added transition tests first (RED), then allowlist/intake integration (GREEN: 49 tests). Amendments clear stale run snapshots while preserving historical invoices/reviews.
- Added service tests first (RED missing module), then confirmed-input baseline orchestration, atomic saved result/review gate, explicit human actions and version/run ownership guards.
- Delegated CLI baseline to service and added private case-state/review commands. Updated CLI monkeypatch tests to observe the actual service runner.
- Added PDF confirmation, amended invoice version lineage, typed/exception model paths, atomic review-storage rollback, cancellation/late result, action replay/scope conflicts, duplicate run/case and wrong-scope recommendation regressions.
- Code/Python/security reviewers approved with no actionable findings; Python cleanup removed unused import/refreshed CLI module description. Final code recheck: 27 service/CLI tests passed.

## Verification
- Baseline: **461 tests passed** in 11.34s. Fetch succeeded; branch contains fetched origin/main (ahead 2, behind 0 before Phase 2F commit).
- Final full suite: `UV_CACHE_DIR=/private/tmp/adjudicator-review-uv UV_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 uv run --no-sync pytest -q -p no:cacheprovider` → **501 passed**. Frozen-file integrity remains green; no frozen core/attack workflows executed.
- Targeted state/intake/service/CLI suite with standard-library trace: **76 passed**; states **26/27 (96.3%)**, investigation **113/121 (93.4%)** executable lines. New modules exceed 80% line coverage without adding a dependency.
- Fresh-process offline CLI smoke: synthetic fake baseline → saved AWAITING_REVIEW → explicit masked export → human acceptance → COMPLETED → identical review replay across new processes. Private original result JSON unchanged.
- `git -c core.whitespace=cr-at-eol diff --check` clean. Existing source CRLF preserved. IDE workspace remains untracked/unmodified.
- `python -m pip_audit --version` failed because module is absent. Dependency vulnerability audit remains unverified; no dependency changes.
- No live model calls, production privacy claim, active cancellation/budget guarantee or crash recovery. Local commit only; no push.

## Pick-up notes
Phase 2G introduces shared engine/follow-up choices; durable execution recovery is Phase 3. Human-requested follow-up must not overwrite old immutable run results or automatically repeat external calls.

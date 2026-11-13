# F-010: Phase 2G shared modes and evidence-dependent choices

Status: DONE (local commit only) · Owner: Codex · Started: 2026-11-12 · Rollback point: `3e94ca3`
Plan reference: PLAN 2G; SRS FR07/FR15/FR16

## Working agreement
Keep `feature/phase2-completion` active. Commit locally; do not push. Preserve untracked IDE workspace; never read/print/stage .env.

## Scope
One engine: baseline uses the original sealed initial packet only; fixed adds core weather; dynamic adds the same weather then finite allowlisted choices from explicit missing passages or invoice/weather gaps. Persist short gap/action records, scoped appended evidence and revised checks. Keep original packet/hash and common recommendation/verification/review rules. Synthetic-only, offline tests and replay weather. Budgets/cancellation/full validation/recovery remain 2H–2J/Phase 3; do not claim those guarantees here.

## Steps
1. [x] Test and implement scoped immutable decision records.
2. [x] Reuse recommendation logic over a separate ledger-backed view without resealing source packets.
3. [x] Implement core weather and finite dynamic policy/clarification rules.
4. [x] Integrate service/CLI/masked export, verify three modes and actual evidence-dependent behavior.
5. [x] Review, update handoff and commit locally.

## Tried
- Planner identified separate ledger-backed recommendation views as necessary to preserve shared packet lineage. Chose finite trusted rules instead of an extra model planner call; this satisfies evidence-dependent selection without new permissions/dependencies.
- Decision contracts/store and engine workers followed RED→GREEN. Parent captured shared recommender import RED before implementing the view; refactored the old baseline wrapper without changing canonical packet/result fields.
- Added separate WorkflowDecision records and additive shared-export decisions array/fixtures. Checks, decisions, evidence and results remain scoped; review gate snapshots short action summaries.
- Fixed/dynamic use validated structured weather fields; only dynamic selects targeted policy retrieval or clarification from actual gaps. Source hash/version/initial-ledger guards fail before tools. Combined context allowance does not reset per retrieval.
- Explicitly tested one identical sealed packet across all three isolated modes. Real pinned-policy follow-up test starts with coverage only, selects exclusions/deductible/period retrieval, adds source entries and resolves an appended-source citation without changing the original hash. Tool attempts are 6 (2 preparation + weather + 3 retrievals), replans 1, model calls 1; policy support remains UNRESOLVED.
- Reviewed source instructions, weather privacy, partial-run replay refusal, cumulative context omissions, same-run citation binding and no-follow-up/contradiction/missing-weather branches. Code, Python, security and TDD reviews approved without remaining actionable findings. Public entrypoint typed and obsolete stub test renamed.

## Verification
- Baseline **501 passed** in 11.28s. Fetch succeeded; branch contains fetched origin/main (ahead 3, behind 0 before this commit).
- Final full suite: `UV_CACHE_DIR=/private/tmp/adjudicator-review-uv UV_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 uv run --no-sync pytest -q -p no:cacheprovider` → **537 passed** in 12.98s. Frozen integrity green; no frozen workflows or live calls.
- New focused suites independently checked by TDD reviewer: **35 passed**. Code review latest related suites: **65 passed**; security related suites: **52 passed**.
- Standard-library trace before final shared-packet test: **34 passed**, engine **153/161 (95.0%)**, decisions store **37/38 (97.4%)** executable lines. No new coverage dependency.
- Fresh-process offline smoke for all three CLI modes: pinned policy + synthetic structured fixture + REPLAYED weather + fake model → exactly one recommendation per mode → saved AWAITING_REVIEW → masked export. Decision counts baseline 0, fixed 0, dynamic 1 (NO_FOLLOWUP for the complete context fixture).
- `git -c core.whitespace=cr-at-eol diff --check` clean; source CRLF preserved. Only relevant files staged; IDE workspace left untracked. .env contents never read/printed/staged.
- `python -m pip_audit --version` failed because module is absent. Dependency vulnerability audit remains unverified; no dependencies changed.
- No global budget/cancellation/recovery guarantee or live semantic accuracy claim. Local commit only, no push.

## Pick-up notes
Next 2H budget enforcement. Do not execute human-requested follow-up by replaying immutable old runs; durable recovery remains later work.

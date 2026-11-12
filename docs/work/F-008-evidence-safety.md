# F-008: Phase 2E versioned evidence views and shared export

Status: DONE (local commit only) · Owner: Codex · Started: 2026-11-12 · Rollback point: `c1df1f3`
Plan reference: PLAN 2E; SRS FR03, SEC01/SEC02/SEC04 (bounded evidence boundary only)

## Working agreement
Keep `feature/phase2-completion` active through Phase 2. Commit locally; do not push.

## Scope
Mask configured exact identifiers and recognizable email/phone spans in actual model evidence views and an explicit shared-export envelope. Preserve canonical private source text, location metadata, ledger bindings and old packet seals. Resolve masked quote proposals against projected source spans before canonical citation storage. Record masking/extraction versions; fail closed on unsupported/malformed projection metadata. Keep trusted query/tool permissions and policy-version validation unchanged. Full PII detection, names/address recognition without configuration, attack scanning, retention and privacy accuracy evaluation remain Phase 3 work; synthetic-only restriction remains.

## Steps
1. [x] Test and implement one stable versioned evidence masker with private reconstruction metadata and quote span resolution.
2. [x] Apply projections to baseline and semantic-verifier outbound payloads; preserve canonical citations and source integrity.
3. [x] Add scoped shared-evidence export with explicit transformed format, no private mapping/key or exact coordinates.
4. [x] Check policy identity, injection permissions, failure paths, reload compatibility and outbound/export boundaries.
5. [x] Review, verify, update project notes and commit locally without pushing.

## Tried
- Added separate metadata/export contracts and synthetic fixtures, leaving existing packet/result fields and historical seals unchanged.
- Core RED→GREEN checks cover configured classes, contacts, deterministic reload, Unicode/whitespace source spans, malformed metadata, ambiguous/partial/fabricated quotes, structural-field privacy and immutability.
- Integrated actual baseline and optional semantic payload projections; updated the existing provenance assertion for the intentionally added private preparation metadata.
- Reviews found two medium edges: raw root policy-version metadata and evidence-reference/privacy collisions. Added regressions, masked root versions/identity, and rejected conflicting baseline references before dispatch. Code/security rechecks approved both fixes; Python review found no critical/high issue.
- Kept normal private output unchanged and added only explicit scoped shared output. No dependencies, frozen data, live calls or external writes.

## Verification
- Baseline before edits: 424 tests pass offline.
- Final suite: `UV_CACHE_DIR=/private/tmp/adjudicator-review-uv UV_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 uv run --no-sync pytest -q -p no:cacheprovider` → **461 passed** in 11.04s. Includes frozen-file integrity, real pinned-policy retrieval/location cases and historical packet loading.
- New boundary/export suites after review fixes: **18 passed**, independently rerun by code/security reviewers; no remaining actionable findings.
- Standard-library trace before final review fixes: evidence masker **135/141 (95.7%)**, export **33/34 (97.1%)** executable lines; targeted suite then 28 passed. Final regressions exercise additional root metadata/collision branches.
- Fresh-process CLI smoke in a temporary directory: synthetic fixture + fake baseline → persisted private result → explicit masked export. Original result JSON and complete SQLite dump unchanged; source lineage matched.
- `git -c core.whitespace=cr-at-eol diff --check` clean. No real environment files staged; no new dependencies.
- `python -m pip_audit --version` failed: module not installed. Dependency vulnerability audit remains unverified; no dependency was added to perform it.
- No live semantic accuracy claim; no frozen core/attack workflows executed. Commit locally only, no push.

## Pick-up notes
Next is Phase 2F execution states. Phase 3 still owns comprehensive sanitizer accuracy and production privacy guarantees; this feature must not remove the synthetic-only restriction.

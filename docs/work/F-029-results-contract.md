# F-029: shared evaluation results contract and analysis handoff

Status: VERIFIED LOCAL CHECKPOINT. Base/rollback: 36969d4 (merged PR #19).
Branch: feature/phase5-results-contract. User approved commit/push after verification.
Plan/SRS: Phase 5B-E analysis/reproducibility preparation; no requirement change.

Build independent versioned export contracts under adjudicator/evaluation, strict
cross-record/file validation, synthetic success/failure/blocked/unknown/missing
examples, schemas and a ready agent handoff. Separate planned tasks from final
records, enforce identity/provenance/duplicates, preserve unknown counters and
usage, separate fake/development/repeat/attack populations, and reference sanitized
saved artifacts for future independent grading. Document exporter field mapping
without changing or enabling the live executor. No metrics implementation or
model/human grading is performed here. No dependencies, DB migration, frozen
source edits, live calls or new execution authority. Test malformed/coercive data,
missing/conflicting records, provenance drift, unsafe artifacts and fixture gates.


## Focused verification and packaging

43 results-contract tests passed (0.96 s): complete/missing plans, all terminal
statuses, duplicate/conflicting finals, provenance/task/group drift, unknown/partial
usage, strict counts, blocked/interrupted semantics, PDF review lineage, unsafe or
linked paths, artifact hashes, schema/example regeneration, CLI fixture gates,
constructed-model bypass, cohort separation and saved-engine field consistency.
No metrics or actual live results were generated. Example bundle validates nine
synthetic tasks; --for-quality intentionally rejects it.

Offline wheel build initially failed on OneDrive-incompatible hardlinks. Retrying
with temporary UV_LINK_MODE=copy succeeded without dependency/lock changes; the
wheel contains adjudicator/evaluation/results.py and no private artifacts. All 21
frozen source hashes match. Full offline regression is running; no staged/committed
or pushed files. Actual exporter/analysis implementation remains separate.

Full offline regression: 1220 passed, two existing Windows skips, one existing
Starlette/httpx warning in 244.80 s. No source changes after this run. All 21
frozen hashes match. No live/frozen workflows, dependencies, commits or pushes.
Next: review/merge this shared interface, then parallel analysis (proposed F-030)
and controlled executor/export work with coordinated task IDs and contracts.

Publication approved by user on 2026-11-17. Executor work will reserve F-031,
leaving proposed F-030 analysis/grading for Ashutosh. Live dispatch still requires
source/review readiness, approved quota and frozen execution provenance.

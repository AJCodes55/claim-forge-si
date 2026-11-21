# F-030: offline evaluation analysis and human grading

Status: DONE (merged PR #22; masked-ID fix on fix/analysis-masked-chunk-ids)
Owner: AJ with Kiro · Started: 2026-11-17 · Rollback point: 16b54cc (merged PR #21)
Branch: feature/phase5-evaluation-analysis
Plan reference: PLAN.md 5C/5E; SRS FR03, FR15–FR17, NFR02 evidence

## Scope
Build the analysis package specified in ASHUTOSH_EVALUATION_HANDOFF.md here instead
of delegating it (user decision 2026-11-17). Offline only: validated v1 bundle plus
grader-only answers -> deterministic metrics.json/tables.md; blank CSV grading
templates and strict import with rater agreement.

Out of scope: unauthorized-action auditing of attacks (Phase 5D, uses traces), PII
and recovery evaluation, live runs, label or contract changes, consensus decisions.

User decisions: build here; attack scoring = outcome vs parent plus saved security
signals; CSV sheets; second-rater subset = protocol repeat_plan.source_case_ids.

## Steps
1. [x] Load/join with lineage checks: eval/analysis/analyze.py `load_bundle`, `load_answers`
2. [x] Outcome metrics per cohort/mode with NO_RESULT column: `outcome_block`
3. [x] Attack-parent groups, repeats: `attack_block`, `repeat_block`
4. [x] Arithmetic vs independent ground truth: `arithmetic_block`
5. [x] Latency/usage with unknowns preserved: `resource_block`, `nearest_rank`
6. [x] Blind CSV templates: `grading_items`, `write_template`
7. [x] Strict import, grounding and agreement: `import_grading`, `grounding_block`
8. [x] Docs: EVALUATION_ANALYSIS.md, DECISIONS D-077, handover/handoff/plan notes

## Tried
- One module rather than separate metrics/grading files: both share the same loaders
  and the CLI is small; kept.
- Recomputing the M1 materiality flag in analysis: dropped; outcome accuracy already
  measures it, and duplicating rule thresholds would drift.
- Calling protocol.verify(): rejected; it rebuilds from current code and would
  reject any later commit. Recomputing the protocol self-hash and the grading hash
  checks the same answer integrity without that coupling.

## Verification
- `uv run pytest -q tests/test_evaluation_analysis.py`: 21 passed (0.29 s), macOS.
  Hand-computed oracle covers accuracy/confusion/null precision, BLOCKED and absent
  records in denominators, nearest-rank boundaries (0.95*20), KNOWN/PARTIAL/UNKNOWN
  tokens, arithmetic mismatch, attack security flags, repeats, seven lineage
  rejections, quality gate, byte-identical reruns, no-overwrite, blind formula-safe
  templates, agreement/disagreements, exact-duplicate dedupe and five malformed-row
  rejections plus conflicting duplicates.
- Full suite, native macOS (`uv run pytest -q --tb=short -rs`): 1277 passed, two
  skips (both native-Windows-only ACL branches), one existing Starlette/httpx
  warning, 118.50 s. First recorded native macOS full run; file-symlink tests ran.

## Pick-up notes
- Real use waits on PDF reviews, quota approval, frozen plan and execution.
- Rerun metrics with `--for-quality --expected-manifest-sha256` for the final table.

## Fix after first real run (2026-11-17)
grading-template rejected every real evidence export: shared exports mask
chunk_id (pol_p8_... -> [POLICY_ID_<hex>]), which fails the PolicyCitation pattern.
Templates now read only the displayed citation fields (GradingCitation/
GradingFinding); the test fixture uses the real masked chunk_id. Metrics never
parsed citations, so the frozen-run metrics are unaffected. 21 tests pass.

## merge-judgments and frozen-run grading (2026-11-21)
Added `merge-judgments` (CSV or Excel by content, strict key coverage, display
columns from the template) so LLM or spreadsheet output becomes a gradable sheet.
29 analysis tests pass (8 new: key-only merge, real xlsx with numeric indexes,
six rejections including a "ROWS GRADED" footer). The LLM file arrived wrapped as
one quoted column per line; it was unwrapped mechanically (every row parsed to the
same 7 fields) before merging. Final graded analysis: var/evaluation/analysis-5sda1fmi-graded.

## Adaptive case study, permission audit and privacy scan (2026-11-21)
Branch feature/phase5-safeguards-case-study. Option (a) chosen for the adaptive
point (report honestly, live demo). 33 analysis tests pass (4 new, hand-derived
oracle: adaptive totals, an injected baseline weather call flagged as a violation,
raw coordinates in a trace detected, changed inputs rejected). Frozen run: 13/45
dynamic course changes, 0 improved, 1 worsened (ATK-05); 0 permission violations
across 153 traces; 0 raw coordinates/IDs/PII spans in 306 shared exports.
Write-up: docs/EVALUATION_RESULTS.md. PLAN.md release checklist 11/12 ticked.

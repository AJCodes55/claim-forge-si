# Agent handoff: evaluation analysis and independent grading

> **Status 2026-11-17:** this package was built in the main workstream as F-030
> (see EVALUATION_ANALYSIS.md). Do not start a parallel implementation; review or
> extend F-030 instead. The text below is kept as the original specification.

## Task for Ashutosh's coding agent

Build the offline results-analysis and human-grading package against the shared
v1 contract. This is one bounded work package; report/PPT remain with Monisha.
Another workstream will implement the controlled live executor and export adapter.
Do not wait for live runs: develop using the committed synthetic examples.

First fetch/check current main and preserve local changes. Read AGENTS.md,
docs/HANDOVER.md, docs/CONSTRAINTS.md, PLAN.md Phase 5, SRS.md, architecture/flow/
decisions notes, EVALUATION_PROTOCOL.md and EVALUATION_RESULTS_CONTRACT.md. Inspect
adjudicator.evaluation.results and tests/test_evaluation_results_contract.py.
Run the example validation command. Check that the shared-contract PR is merged;
if it is not, coordinate its branch before starting rather than building against
an older main. Propose a short scope/acceptance summary, then implement the bounded
package without redesigning the application.

## Interface you can rely on

- Import Manifest/ResultRecord/validate_bundle from adjudicator.evaluation.results.
- Use eval/results/examples, generated JSON schemas and documented exporter mapping.
- Validate before aggregating. Use the manifest's planned tasks as denominators.
- Treat examples as SYNTHETIC_FIXTURE tests; never publish them as model results.
- Keep implementation under eval/analysis/, focused tests, docs/EVALUATION_ANALYSIS.md
  and your work file. Proposed next work ID: F-030, subject to current repository
  work index. Coordinate shared handoff/decision updates as required by AGENTS.md.
- Do not edit results contract, live runner, application/security modules or frozen
  data without first agreeing an interface change with the executor workstream.

## Build and verify

1. Deterministic metric calculation from validated saved records plus the separate
   grader-only truth file. Join exact source IDs, validate label coverage/duplicates
   and dataset/protocol lineage before scoring; never infer truth from predictions.
2. Per-mode core repetition-1 confusion matrices with three outcomes plus NO_RESULT,
   accuracy and per-class precision/recall. Use all planned cases; report zero
   denominators as null with counts. Keep blocked/failed/cancelled/invalid/interrupted/
   missing result counts visible. Saved conservative fallbacks retain their prediction.
3. Separate development diagnostics, primary core, attack-parent groups and repeats.
   Follow the preregistered protocol; repeats/variants are not independent samples.
4. Active latency p50/p95 using nearest rank with known n and missing n; preserve
   known partial failure durations separately from saved-result quantiles. Exclude
   unstarted BLOCKED tasks from latency samples while retaining their planned
   outcome/failure counts. Show model/tool/replan counts and complete vs
   partial/unknown token usage separately. Dollars remain UNKNOWN without verified
   pricing. Do not claim speed/cost gains from fake runs or omit setup limitations.
5. Human-grading templates keyed by run_set_id/task_id/finding_id/citation index/
   rater_id. Capture citation existence/location separately from semantic support
   SUPPORTED/UNSUPPORTED/UNCLEAR, uncited material findings and unavailable evidence.
   Human judgments start blank: neither model verifier output nor an AI-written
   judgment is an independent human assessment.
6. Import strict reviewer records, reject unknown/duplicate/conflicting identities,
   preserve independent judgments before consensus, calculate agreement with its
   denominator, and retain disagreements. The protocol calls for one grader on all
   primary findings and a second on the predeclared six-case subset across modes.
   Actual identities/ratings are supplied by humans later, not invented by the agent.
7. Produce machine-readable metrics and readable tables from saved inputs. Repeating
   the analysis must reproduce the same outputs. Include provenance/limitations.

Test absent results, zero predictions/classes/citations, exact/conflicting duplicate
records, wrong truth/source IDs, fake/live/development/cohort mixing, repeated trials,
unknown/partial usage, failed timings, missing evidence, malformed human judgments
and rater disagreement. Add a small independently calculated synthetic oracle so
metric tests cannot merely mirror the implementation. Keep the example validation
and relevant existing checks passing.

## Stop conditions and handoff

No live model calls, frozen workflow execution, label/source edits, fabricated human
ratings, security redesign or dependency additions without explicit approval. Never
read/print/share .env contents; actual outputs stay private under ignored var/.
Do not commit/push until requested. Respect the latest user instruction over any
older standing autopush text. Do not merge PRs or reset/discard teammate changes.

When finished, report what was implemented, exact commands/test evidence, uncovered
limits and any interface questions. Update required work/handoff/decision docs.
Deliver one reviewable branch/checkpoint. Final human reviews, quota approval,
frozen live execution and report/PPT are outside this coding package.

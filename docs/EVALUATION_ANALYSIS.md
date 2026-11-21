# Offline evaluation analysis and human grading (F-030)

`eval/analysis/analyze.py` turns a finished evaluation-results-v1 export plus the
grader-only answers into `metrics.json` and `tables.md`, and produces blank CSV
grading sheets for human citation review. It never calls a model, tool or workflow
and never edits results, labels or frozen data. No real run has been analyzed yet;
the tests use a hand-built synthetic bundle.

## Inputs

| Input | Where it comes from | Checks before scoring |
| --- | --- | --- |
| Results bundle | `controlled.py execute/export` (var/evaluation/execution-*) | Full `validate_bundle`; saved InvestigationResult artifacts parsed for non-fixture profiles |
| Protocol directory | `protocol.py prepare` (var/evaluation/protocol-*) | protocol.json self-hash, same protocol_hash and core dataset_version as the manifest, grading.jsonl hash |
| Grading sheets (optional) | Filled copies of the generated CSV templates | Exact header, known keys only, allowed values, no conflicting duplicates |

Every planned source must have exactly one answer row with the same split and
attack parent. Any mismatch rejects the run with a fixed message; nothing is guessed.

## Commands

```text
uv run python eval/analysis/analyze.py grading-template EXECUTION_DIR PROTOCOL_DIR --rater-id R1 --out var/evaluation/grading-R1.csv
uv run python eval/analysis/analyze.py grading-template EXECUTION_DIR PROTOCOL_DIR --rater-id R2 --second-rater-subset --out var/evaluation/grading-R2.csv
uv run python eval/analysis/analyze.py metrics EXECUTION_DIR PROTOCOL_DIR --out var/evaluation/analysis-NAME [--grading var/evaluation/grading-R1.csv var/evaluation/grading-R2.csv --primary-rater R1]
```

For the final primary result add `--for-quality --expected-manifest-sha256 HASH`
using the hash from the human-approved frozen plan. Without it, every output says
"Not quality evidence". Output directories and template files must not already
exist; the tool never overwrites earlier analysis or a grader's sheet. Keep all
outputs under ignored `var/`: sheets contain masked policy excerpts, which are
private educational material.

## What metrics.json contains

- **primary_core / development / attacks**, each per mode:
  - `outcomes`: planned count, accuracy over all planned tasks, a 3x4 confusion
    matrix (true outcome rows; three predictions plus NO_RESULT), per-class
    precision/recall, status counts (absent records count as MISSING) and reason codes.
  - `arithmetic`: saved deterministic checks compared with the independent
    `arithmetic_ground_truth` (status and every line/subtotal/tax/total expected value).
  - `resources`: nearest-rank p50/p95 active time for saved results, partial
    checkpoint durations separately, blocked tasks excluded from latency but counted,
    model/tool/replan totals with known/unknown counts, tokens split KNOWN/PARTIAL/UNKNOWN,
    setup time and `cost_usd: UNKNOWN`.
- **attacks.groups**: each variant under its parent with attack type, expected
  security behavior and per-mode prediction plus whether a security signal or
  SECURITY_REVIEW_REQUIRED stop was saved. Unauthorized-action auditing is Phase 5D work.
- **repeats**: repetition-2 predictions paired with repetition 1 (agreement, not new samples).
- **grounding** (only with grading sheets): primary-rater citation location and
  support counts over all returned citations, material findings and uncited material
  findings, unavailable evidence per mode, and raw agreement with each other rater
  per field, with the list of disagreements.
- **provenance**: run set, protocol, build, profile, model, weather mode, bundle
  status, missing task IDs, quality flag and SHA-256 of every input file.

Ratios are `{numerator, denominator, value}`; a zero denominator gives `value: null`.
Running the same command on the same inputs produces byte-identical files.

## Grading sheets

Rows cover saved results for primary core repetition 1. Each finding gets one row
(`citation_index` blank) for `material` YES/NO and overall `support`; each citation
gets a row for `location_correct` YES/NO and `support` SUPPORTED/UNSUPPORTED/UNCLEAR.
Mode, triage outcome and the model verifier's own support status are not shown, so
the grader judges blind. Text beginning with `= + - @` is prefixed with `'` so a
spreadsheet cannot run it as a formula.

`--second-rater-subset` limits the sheet to the six cases in the protocol's
`repeat_plan.source_case_ids` (two per outcome, chosen by source ID before any
predictions). That is the "same six predeclared stratified source cases" in
EVALUATION_PROTOCOL.md. Import keeps both raters' judgments; agreeing on a final
consensus is a separate human step. Blank cells count as ungraded, never as a pass.
Only the judgment columns are read back; edits to display or notes columns are ignored.

## Limits

- Not run on real evaluation output yet: needs PDF reviews, quota, the frozen
  plan and execution first (CONTROLLED_EVALUATION.md).
- Saved results without an evidence export are listed as evidence-unavailable;
  they are not graded as zero citations.
- PDF-case arithmetic reflects the human-confirmed invoice values.
- Synthetic fixture bundles carry stub result artifacts, so arithmetic and security
  fields are empty for them.

## Merging judgments from another tool (LLM judge or Excel)

```text
uv run python eval/analysis/analyze.py merge-judgments BLANK_TEMPLATE.csv JUDGMENTS --rater-id ID --out GRADED.csv
```

JUDGMENTS is a CSV or Excel file (detected by content, so a workbook saved with a
.csv name works) with at least task_id, finding_id, citation_index,
location_correct, support, material and notes. Every template row must appear
exactly once; unknown keys, conflicting repeats, invalid values, wrong-row fields
and trailing lines such as "ROWS GRADED: 147" reject. Display columns always come
from the blank template, so the tool's output cannot change the excerpts being graded.
Pass the merged files to `metrics --grading ... --primary-rater ID`.

## Frozen-run grading (2026-11-17/21)

Primary rater `llm-judge`: an external LLM given the blank R1 sheet, the policy PDF
and a fixed prompt, returning key + judgment rows (147/147). Human check `R2`: one
team member graded the 32-row subset by hand from GRADING_INSTRUCTIONS.md without
AI tools or the LLM output. An earlier R2 that had been filled in by the LLM was
discarded, not used. Agreement with the human: location 14/14, material 18/18,
support 21/26 (5 disagreements, all on coverage statements citing only the general
insuring clause: human SUPPORTED x4 / UNSUPPORTED x1 where the LLM said UNCLEAR).
Results are LLM-judge grounding validated on a small human subset, not
human-graded grounding. The seven uncited material findings per mode are rule-M1
invoice-arithmetic findings, which need no policy citation.

## Adaptive case study and safeguards sections (2026-11-21)

`metrics` now also writes `adaptive` (each first-run dynamic task paired with fixed
control: decisions other than NO_FOLLOWUP, effect IMPROVED / WORSENED /
SAME_PREDICTION / DIFFERENT_BOTH_WRONG) and `safeguards`: a permission audit of
every CALL_DISPATCHED trace event against the engine's MODE_TOOL_ALLOWLIST and
expected argument policy, and a privacy scan of shared evidence/trace exports for
raw submitted coordinates, raw source case IDs and scanner PII. The protocol's
inputs.jsonl is hash-checked before the scan. Results: docs/EVALUATION_RESULTS.md.

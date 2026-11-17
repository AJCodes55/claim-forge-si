# F-025: Phase 5 preregistered comparison protocol

Status: DRAFT PREPARATION IMPLEMENTED AND VERIFIED; checkpoint commit approved by user.
Branch: feature/phase5-evaluation-protocol
Base/rollback: cd6b57e (merged integration PR #15, contains e5d2dc8).
Scope: PLAN 5A and planning side of 5B. Prepare/verify a deterministic private
protocol bundle with source/code/lock hashes, label-free typed inputs, separate
grading records, isolated three-mode jobs and predeclared analysis rules. Do not
run frozen workflows, tune on holdouts, call live/paid endpoints or claim measured
results. macOS verification is explicitly deferred by user; keep it pending.

Check dataset counts/freeze/source identity, attack-parent labels, PDF references,
weather fault enums, identical shared-initial-packet intent, label leakage and
artifact tamper/drift. Record real prerequisites for the next execution harness,
including verified shared packet reuse, PDF review and approved live quota. No
new dependency, schema/API/DB change, dataset importer or design redesign.

## Completed and verification

Utility: eval/comparison/protocol.py prepare/verify; documentation:
docs/EVALUATION_PROTOCOL.md and eval/comparison/README.md. Hash-bound private
protocol/input/grading/task artifacts; 57 sources, 189 proposed task plans
(90 core primary/45 attacks/36 development/18 proposed repeat tasks). These are
plans, not results. Case/run/mode namespaces stay distinct; equal initial-packet
groups are a constraint pending actual executor proof. Course gpt-5-nano/low,
replayed weather and original 2/8/120s/36000 ceilings are explicit draft controls.

14 targeted tests pass; full offline suite **1097 passed, 2 existing Windows
skips, 1 existing warning in 147.63 s**. Pydantic test-loader registration and
allowlisting the already-frozen policy source were corrected during development.
No live/model/tool or frozen workflow execution occurred. Grader fields/reference
PDF answers are absent from typed runner inputs/tasks. Unexpected frozen paths,
cross-case declaration IDs, links/out-of-directory artifacts and tamper reject.

CORE-15 and ATK-12 contain null policy dates; preserve remaining declaration facts
in partial_declarations and explicitly block, rather than invent/drop inputs.
All ten PDF sources require actual confirmation; no dummy artifact ID escapes.
Dataset/claim/PDF/weather/policy/code/lock hashes pin sources. Verification is a
local consistency check, not protection against a host owner replacing all code.
No app/contract/API/DB/dependency or frozen input changes. New work stays local.

## Next chunk and known limits

Implement/verify shared sealed initial packet reuse in the execution harness and
safe partial-date declaration support without weakening policy checks; then do
development-only dry runs. Collect PDF confirmation records, agreed reviewer
identities and approved live task/repeat quota; commit/freeze the protocol/executor
before held-out runs. No tuning on core/attack inputs. Actual metric analysis,
safeguards/PII/recovery evaluation and report/PPT/demo remain later. macOS remains
explicitly deferred by user. Raw byte hashes can differ across checkout platforms;
no native cross-platform verification is claimed. No commit/push until user approves.

## Additional requested stress review

Pinned docs/EVALUATION_PROTOCOL.md so changes to grading rules invalidate prior
protocols. Added tests for normative rubric drift, answer leakage with recomputed
artifact/protocol hashes, and artifact size bounds. All 17 focused tests pass.
Four concurrent prepare/verify subprocess pairs use separate directories and
produce identical hashes, with zero workflow/model/tool executions. No frozen
input or model tuning; no commit/push. Full post-fix result recorded below when done.
See HANDOVER for the five remaining practical work chunks after this checkpoint.

## Final F-025 post-stress verification

Full offline suite: **1100 passed, 2 existing Windows skips, 1 existing warning in
113.53 seconds**. All 17 focused protocol tests and four parallel prepare/verify
pairs passed. Stress bundle var/evaluation/protocol-47hlldg3 verifies with hash
fa29ce0fc79b379ac993b9af3ec8d40000701d1427b1a2c249f62d37d9d1f6b9.
All 21 frozen hashes remain unchanged; no application/dependency changes, no
model/tool/frozen workflow execution and no files staged/committed/pushed.
Scoring-document pinning invalidates old pre-fix bundles by design. Current draft
is ready for user review before commit; execution prerequisites remain pending.

User approved the verified checkpoint commit; completed-feature push follows the standing agreement. No PR merge, paid run or frozen evaluation execution authorized. Regenerate private drafts after the commit changes the pinned build revision.

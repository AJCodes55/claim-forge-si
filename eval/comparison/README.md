# Draft three-mode comparison protocol

Run `uv run python eval/comparison/protocol.py prepare` from the checkout, then
`uv run python eval/comparison/protocol.py verify var/evaluation/protocol-DIRECTORY`.
Only metadata/input/grading/task preparation runs; there is no execute command.
Private artifacts remain ignored under var/evaluation. No .env, model call, tool
call or frozen workflow run occurs. Do not use this command as model-quality data.

Read [the protocol and outstanding executor prerequisites](../../docs/EVALUATION_PROTOCOL.md).
Keep grading.jsonl, expected labels/rationales and PDF reference invoices outside
runner/model projections. Drafts are source/build-bound; regenerate after changes.


F-026 adds `uv run python eval/comparison/runner.py dry-run BUNDLE` for development
only with fake-model/replayed weather. Three modes share one sealed packet and
have separate DBs. Holdouts, live mode and automatic PDF confirmation are disabled.
Read [runner boundaries and nullable-date support](../../docs/EVALUATION_RUNNER.md).
Regenerate protocol v2 bundles after code/rubric changes; old drafts reject.

PDF intake/review: see [PDF_REVIEW_CHECKPOINTS.md](../../docs/PDF_REVIEW_CHECKPOINTS.md)
for source-bound drafts, explicit human confirmation and verified private receipts.
F-028 adds optional `--pdf-review-workspace WORKSPACE` to the development-only fake
runner. Only verified same-protocol confirmed snapshots can dispatch; pending PDFs
block and invalid supplied checkpoints fail. Original reviews remain untouched.

F-031 provides `controlled.py inspect/freeze/execute/export` with committed-input,
explicit plan-approval and one-shot session gates. See
[CONTROLLED_EVALUATION.md](../../docs/CONTROLLED_EVALUATION.md). Protocol v3 is a
draft until those prerequisites are met; runner.py remains development/fake-only.

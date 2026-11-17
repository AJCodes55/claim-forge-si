# Draft three-mode comparison protocol

Run `uv run python eval/comparison/protocol.py prepare` from the checkout, then
`uv run python eval/comparison/protocol.py verify var/evaluation/protocol-DIRECTORY`.
Only metadata/input/grading/task preparation runs; there is no execute command.
Private artifacts remain ignored under var/evaluation. No .env, model call, tool
call or frozen workflow run occurs. Do not use this command as model-quality data.

Read [the protocol and outstanding executor prerequisites](../../docs/EVALUATION_PROTOCOL.md).
Keep grading.jsonl, expected labels/rationales and PDF reference invoices outside
runner/model projections. Drafts are source/build-bound; regenerate after changes.

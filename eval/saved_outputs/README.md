# Saved outputs of the main evaluation

The files needed to regenerate every results table in the report, copied from the
ignored `var/evaluation/` folder. Nothing here was edited.

- `execution-5sda1fmi/`: run manifest, plan, task results and per-task artifacts.
  Left out because the analysis does not read them: per-run SQLite databases,
  intake folders and run logs (about 78 MB).
- `protocol-ast7zlwd/`: the frozen protocol and grader-only answers.
- `grading-5sda1fmi/`: citation grades from the LLM judge (`graded-R1-llm.csv`, 147
  rows) and from one team member by hand (`graded-R2-human.csv`, 32 rows). The judge
  prompt is reconstructed in `eval/judge_prompt.md`.

Regenerate the tables (no API key or network needed):

```
uv run python eval/analysis/analyze.py metrics \
  eval/saved_outputs/execution-5sda1fmi eval/saved_outputs/protocol-ast7zlwd \
  --out var/evaluation/analysis-NEW --for-quality \
  --expected-manifest-sha256 \
    ed35aca8ff656e20fcc6f310437cc8090b7f68f9c42c757754aa2fbb831003c1 \
  --grading eval/saved_outputs/grading-5sda1fmi/graded-R1-llm.csv \
            eval/saved_outputs/grading-5sda1fmi/graded-R2-human.csv \
  --primary-rater llm-judge
```

The manifest hash check proves this is the exact bundle that was analyzed.

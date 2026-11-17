# Synthetic saved-results interface examples

All examples are invented contract fixtures, not measured claims/model results.
No real claimant data, policy excerpts, credentials or grader labels appear here.

```text
uv run python -m adjudicator.evaluation.results eval/results/examples --require-complete
uv run python eval/results/build_examples.py
```

The --for-quality check intentionally rejects these fixtures. Python semantic
validation supplements the generated manifest/result JSON schemas. See
[contract and exporter mapping](../../docs/EVALUATION_RESULTS_CONTRACT.md) and
[analysis agent handoff](../../docs/ASHUTOSH_EVALUATION_HANDOFF.md).

The nine planned tasks cover three saved predictions and six non-result terminal
states, including blocked, failed, invalid, cancelled, interrupted and lost results.
One saved NEEDS_INFORMATION includes a model-fallback diagnostic. Token examples
include complete known totals, partial lower bounds and explicit unknowns. Missing
records are tested by omitting a planned terminal row; they never change the plan.

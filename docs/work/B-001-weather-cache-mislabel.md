# B-001: Weather cache miss labeled CACHED

Status: DONE · Found: 2026-11-09 during Phase 1F tests · Commit: `68eafe4`

## How it was found
A CACHED-mode call with no cache file fell through to a live fetch but the `ToolResult` still said `provenance_mode=CACHED`, which would misreport live data as cached in evaluation.

## Cause
The `result()` closure in `tools/weather.fetch_wind` captured `mode` as a default argument at definition time, so reassigning `mode = LIVE` on a cache miss had no effect.

## Fix
`result()` reads `mode` from the enclosing scope when called, so the fallback assignment is reflected.

## Verification
`tests/test_weather.py::test_cached_miss_fetches_live_and_labels_live` asserts `provenance_mode == LIVE` after a miss; full suite green.

## Lesson
Provenance labels are evaluation data; test every mode transition, not only the happy path.

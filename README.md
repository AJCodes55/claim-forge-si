# Adjudicator (Project 2)

Local wind-damage roof-claim triage prototype. Requirements: [SRS.md](SRS.md). Build plan: [PLAN.md](PLAN.md). Source checks: [docs/source_validation.md](docs/source_validation.md).

## Setup

```bash
uv sync                      # pinned versions in uv.lock
cp .env.example .env         # paste your course key into COURSE_LLM_API_KEY (Portkey URL and gpt-5-nano are preset)
uv run pytest -q             # expected: all tests pass, no network or credentials needed
```

## Phase 1 commands

```bash
# Invoice arithmetic -> status CONSISTENT | MISMATCH | UNRESOLVED
uv run adjudicator arithmetic tests/fixtures/contracts/ClaimInput__structured_mismatch.json

# Weather adapter (LIVE | CACHED | REPLAYED); REPLAYED works offline with the committed fixture
uv run adjudicator weather-check --lat 32.78 --lon -96.8 --time 2024-05-28T17:00:00-05:00 --tz America/Chicago --mode REPLAYED

# Course model connectivity (needs .env)
uv run adjudicator model-check

# ONE_PASS_BASELINE; --fake-model runs offline and labels the result model_id "fake-model"
APP_PROFILE=test uv run adjudicator baseline tests/fixtures/contracts/ClaimInput__structured_mismatch.json \
  --chunks tests/fixtures/policy_chunks_synthetic.json --fake-model
# expected: triage_outcome FLAGGED_FOR_INVESTIGATION (arithmetic line L1), saved to var/runs/<run_id>.json
```

Only synthetic, pre-sanitized inputs may be run until the Phase 3 PII sanitizer exists.

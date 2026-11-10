# Phase 1 source-validation record (PLAN 1B, SRS "Source validation gate")

## Weather: Open-Meteo Historical Weather API — PASSED sample query, terms to confirm

| Item | Observed 2026-11-10 |
| --- | --- |
| Endpoint | `https://archive-api.open-meteo.com/v1/archive` (fixed in `tools/weather.py`) |
| Sample query | `uv run adjudicator weather-check --lat 32.78 --lon -96.8 --time 2024-05-28T17:00:00-05:00 --tz America/Chicago --mode LIVE` |
| Result | `OK`, 715 ms, max wind 20.4 mp/h, max gust 33.8 mp/h, 13/13 hours in the ±6 h window, 0 missing |
| Variables | `wind_speed_10m`, `wind_gusts_10m` (hourly) |
| Units | `mp/h` as returned with `wind_speed_unit=mph` |
| Time | Queried in UTC (`timezone=UTC`, `timeformat=unixtime`); the adapter converts the incident's offset time to UTC |
| Spatial | Requested 32.78, -96.80; source returned grid cell 32.794376, -96.8215, elevation 130 m. Resolution is not published per response; record the returned grid cell instead of a fixed km figure |
| Data type | Modeled reanalysis/forecast-model blend (`models` default), not station observations |
| Date coverage | 1940 to present; a query for 2026-11-09 (one day before validation) also returned values |
| Missing data | HTTP 200 with null arrays maps to `NO_DATA`; HTTP 400 `{"reason": ...}` maps to `INVALID_INPUT` |
| Replay fixture | `data/weather_fixtures/7a36628f…eac3.json` recorded from the query above; replays are labeled `REPLAYED` |
| Permitted use | **TO CONFIRM**: Open-Meteo states free non-commercial use with CC BY 4.0 attribution; verify at open-meteo.com/en/terms and record course approval |
| Interpretation limit | Regional gridded values cannot prove or disprove property-level roof damage; missing or low values are never evidence of fraud |

## Policy corpus — OPEN (blocks Phase 2 retrieval and labeled cases)

No HO-3 PDF has been selected. Required before use: origin, permitted use, version, SHA-256, page count, effective scope, page map at `data/policies/ho3_sample_policy_v1.pdf` with `configs/policy_manifest.json`. `HO3_TX_WIND_V1` / `2026.1` are internal placeholders. Tests use `tests/fixtures/policy_chunks_synthetic.json`, which is labeled synthetic and is not policy language.

## Course model — OPEN

Model `@30875-fall26-openai/gpt-5-nano` via the Portkey gateway `https://api.portkey.ai/v1` (OpenAI-compatible `/chat/completions`, Bearer key). The client sends `max_completion_tokens` and no `temperature`, because GPT-5 models reject `max_tokens` and non-default temperature. Hidden reasoning tokens count against `max_completion_tokens`.

Observed 2026-11-10 (`uv run adjudicator model-check`): `ok`, served model `gpt-5-nano-2025-08-07`, 5.7 s, `usage` reported including `reasoning_tokens` (128 of 142 completion tokens). JSON-only replies parsed without `response_format`. Still open: rate-limit/quota limits and native structured-output support.

Live baseline on the synthetic fixtures (prompt `baseline-v1`, cap 4000):

| Fixture | Trusted outcome | Model proposed | Tokens | Active ms |
| --- | --- | --- | --- | --- |
| structured_ready | READY_FOR_REVIEW | READY_FOR_REVIEW | 3245 | 17707 |
| structured_mismatch | FLAGGED_FOR_INVESTIGATION | FLAGGED_FOR_INVESTIGATION | 4049 | 20232 |
| structured_no_tax_rule | NEEDS_INFORMATION | FLAGGED_FOR_INVESTIGATION | 3222 | 16449 |

The third row shows the trusted precedence rule overriding an unverified model flag. These are smoke tests on three synthetic cases, not evaluation results.

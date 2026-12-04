# Adjudicator: wind-damage roof claim triage

A local prototype that helps a claims adjuster sort homeowner roof-damage claims
caused by wind. It checks the repair bill, the weather at the incident, and the
policy, then recommends one of three outcomes for a person to review.

UT Austin MSIS, Agentic AI, Project 2. All case data is synthetic.

| Outcome | Meaning |
| --- | --- |
| **READY FOR REVIEW** | All six required checks passed. A person still decides. |
| **NEEDS INFORMATION** | Something is missing or could not be verified. |
| **FLAGGED FOR INVESTIGATION** | A provable problem: bill math, policy dates or a stated excluded cause. |

The app never approves, pays or rejects a claim, and never calls anything fraud.

## What it does

- **Claim intake:** typed entry or PDF invoice upload. PDF values must be confirmed
  by a person before any check runs. Property address search (US) and policy dates
  and amounts.
- **Invoice arithmetic:** every line, subtotal, tax and total recalculated in code
  (Decimal, ROUND_HALF_UP). Unexplained gaps are named with their amount.
- **Weather:** historical wind for the incident place and time from Open-Meteo
  (live, cached or replayed). Context only: low wind is never evidence against a claim.
- **Policy retrieval with citations:** page-bound chunks of one pinned HO-3 policy
  PDF, keyword search, and quotes checked against the source page.
- **Three workflow modes:** one-pass baseline, fixed sequence, and a bounded dynamic
  workflow that chooses its next step from the evidence gaps.
- **Human review:** keep, change or request more evidence; approved follow-ups resume
  within the claim's original budget. Saved claims are immutable; **Copy to new claim**
  starts an editable copy.
- **Safeguards:** PII masking before model calls, prompt-injection screening,
  tool allowlists, token/time/tool budgets, crash recovery, sanitized traces.

## How it works

```
Claim + invoice ──► Code: bill math, weather, policy passages
                        │
                        ▼
                 Code: choose next step (dynamic mode only)
                        │
                        ▼
                 AI recommender: findings with policy quotes
                        │
                        ▼
                 AI checker: does each quote support its finding?
                        │
                        ▼
                 Code rules (M1–M3, six required checks) ──► outcome ──► Person decides
```

The model (course-managed **gpt-5-nano**) explains and cites. Code calculates,
verifies and decides the outcome. A person approves. Details:
[ARCHITECTURE](docs/ARCHITECTURE.md), [FLOW](docs/FLOW.md).

## Tech stack and dependencies

| Area | Choice |
| --- | --- |
| Language | Python 3.12+ |
| Package manager | [uv](https://docs.astral.sh/uv/) (versions pinned in `uv.lock`) |
| Web API | FastAPI + Uvicorn (local loopback only) |
| UI | Plain HTML, CSS and ES modules served by the API (no build step) |
| Storage | SQLite (one local file per server) |
| Model | Course Portkey gateway, `gpt-5-nano`, low reasoning |
| Weather | Open-Meteo Historical Weather API (free, no key) |
| Address search | Photon / OpenStreetMap (free, no key; live mode only) |

Runtime dependencies (`pyproject.toml`): `fastapi`, `uvicorn`, `pydantic`,
`pydantic-settings`, `httpx`, `pypdf`, `python-multipart`, and `tzdata` on Windows.
Development: `pytest`. Optional: **Node.js** to run the UI unit tests (they are
skipped without it; the browser UI does not need Node).

## Prerequisites

- Python 3.12 or newer
- uv (tested with 0.11)
- Optional: Node.js with `node --test` (tested with v26) for the UI unit tests
- For live mode only: a course API key for the Portkey gateway

## Setup

```bash
git clone https://github.com/AJCodes55/claim-forge-si.git
cd claim-forge-si
uv sync --locked                 # Windows/OneDrive: uv sync --locked --link-mode copy
cp .env.example .env             # then paste your key into COURSE_LLM_API_KEY
uv run pytest -q                 # offline, no key needed
```

Expected: all tests pass, with two Windows-only symlink tests skipped on accounts
without symlink rights.

## Configuration (`.env`)

Never commit `.env`. Tests and offline mode need no key.

| Variable | Default | Purpose |
| --- | --- | --- |
| `APP_PROFILE` | `live` | `live` = course model; `test` = offline fixtures and fake model |
| `COURSE_LLM_BASE_URL` | `https://api.portkey.ai/v1` | Course gateway |
| `COURSE_LLM_API_KEY` | empty | Your key (live mode only) |
| `COURSE_LLM_MODEL` | `@30875-fall26-openai/gpt-5-nano` | Model route |
| `COURSE_LLM_REASONING_EFFORT` | `low` | `minimal`, `low`, `medium`, `high` |
| `WEATHER_MODE` | `LIVE` | `LIVE`, `CACHED` or `REPLAYED` (recorded fixtures) |
| `SQLITE_PATH` | `var/adjudicator.sqlite3` | Local database |
| `UPLOAD_ROOT` | `var/uploads` | Private PDF storage |
| `MAX_TOKENS` | `60000` | Token cap for one claim, follow-ups included |
| `MAX_REPLANS` / `MAX_TOOL_ATTEMPTS` / `MAX_ACTIVE_SECONDS` | `2` / `8` / `120` | Other per-claim limits |
| `UPLOAD_MAX_MB` | `10` | PDF size limit |

A `MAX_TOKENS` exported in your shell overrides `.env`. If `test_settings_defaults`
fails, run tests with `env -u MAX_TOKENS uv run pytest -q`.

## Run the app

**Offline demo** (fake model, recorded weather, no key, no cost):

```bash
SQLITE_PATH=var/offline/claims.sqlite3 UPLOAD_ROOT=var/offline/uploads \
  uv run adjudicator serve --offline
```

**Live** (course model; uses quota):

```bash
SQLITE_PATH=var/demo/claims.sqlite3 UPLOAD_ROOT=var/demo/uploads \
  uv run adjudicator serve --port 8050
```

Open http://127.0.0.1:8000/ (or the port you chose). The top bar shows
**Offline demo** or **Course model**. Use a separate database per mode.

Try it:

1. Pick a sample case, for example **DEV-009**, and choose **Open sample case**.
2. **Review repair bill → Save claim → Check claim**.
3. Read the **Recommendation** card, then open **Evidence checks**.
4. Go to **Human review** and record a decision.

Sample cases worth showing: DEV-009 (bill math, FLAGGED), DEV-010 (policy expired,
FLAGGED), DEV-005 (missing tax, NEEDS INFORMATION), DEV-003 (clean claim; READY is
the label but not reliably reached). Full guide:
[TEST_CASE_WALKTHROUGH](docs/TEST_CASE_WALKTHROUGH.md); scripted demo:
[DEMO_SCRIPT](docs/DEMO_SCRIPT.md).

## Command-line tools

```bash
# Invoice arithmetic -> CONSISTENT | MISMATCH | UNRESOLVED
uv run adjudicator arithmetic tests/fixtures/contracts/ClaimInput__structured_mismatch.json

# Weather lookup (REPLAYED works offline)
uv run adjudicator weather-check --lat 32.78 --lon -96.8 \
  --time 2024-05-28T17:00:00-05:00 --tz America/Chicago --mode REPLAYED

# Course model connectivity (needs .env)
uv run adjudicator model-check

# Investigate a claim file offline in dynamic mode
uv run adjudicator investigate tests/fixtures/contracts/ClaimInput__structured_ready.json \
  --mode DYNAMIC_ADAPTIVE_WORKFLOW --weather-mode REPLAYED --fake-model

# Inspect, review and export a saved case
uv run adjudicator case-state --case-id CASE-ID
uv run adjudicator export-trace --case-id CASE-ID --run-id RUN-ID > trace.json
```

All subcommands: `uv run adjudicator --help`. Review, resume and recovery JSON
formats: [REVIEW_RESUME](docs/REVIEW_RESUME.md), [RECOVERY](docs/RECOVERY.md).

## Tests and release check

```bash
uv run pytest -q                              # full offline suite
node --test tests/ui/*.test.mjs               # UI unit tests (optional)
uv run python scripts/check_local_release.py  # real server, nine end-to-end groups
```

The release check starts its own server on fresh storage with a fake model and
replayed weather, and never touches your database. A pass shows the system works
end to end; it is not a measure of model quality. See
[RELEASE_READINESS](docs/RELEASE_READINESS.md).

## Results

The main evaluation was preregistered, frozen and run once (build `13347ac`,
153 tasks on 45 held-out synthetic cases, course gpt-5-nano, replayed weather).

| | Baseline | Fixed | Dynamic |
| --- | --- | --- | --- |
| Core accuracy (30 cases) | 17/30 | 17/30 | 17/30 |
| False READY | 0 | 0 | 0 |
| FLAGGED precision | 7/7 | 7/7 | 7/7 |
| Arithmetic vs independent truth | 30/30 | 30/30 | 30/30 |
| Median active time | 9.3 s | 22.1 s | 21.7 s |

No case reached READY: the "no exclusion applies" check was never proven with a
verified quote, and the code correctly refused. The dynamic mode changed course on
13 of 45 cases but never improved an outcome. A later **post-hoc** follow-up (F-034,
designed after seeing these cases) reached 19/30 in dynamic mode with 2 correct READY
and 0 false READY, with grounding caveats.

Every number and caveat: [REPORT_NUMBERS](docs/REPORT_NUMBERS.md),
[EVALUATION_RESULTS](docs/EVALUATION_RESULTS.md), [FOLLOWUP_RESULTS](docs/FOLLOWUP_RESULTS.md).

## Repository layout

```
src/adjudicator/
  api/          FastAPI app, dev-case picker, address lookup
  contracts/    Pydantic schemas (single source of truth)
  ingestion/    claim intake, PDF upload and extraction
  retrieval/    policy chunking and search
  tools/        invoice arithmetic, weather adapter
  verification/ citation location and support checks
  workflows/    three modes, outcome rules, review, resume, recovery
  security/     PII masking, injection screening
  storage/      SQLite ledger, checks, traces, exports
  ui/           browser UI (HTML/CSS/ES modules)
configs/        pinned policy manifest
data/cases/     dev (12), core (30, frozen), attack (15, frozen) cases and PDFs
data/weather_fixtures/  recorded weather for replay
eval/           evaluation protocol, comparison, analysis, PII and injection suites
scripts/        case builder, release check, token measurement
tests/          pytest suite and UI tests
docs/           design, decisions, results, demo and handover notes
```

## Data and safety rules

- Synthetic data only. Do not enter real names, addresses or claim details; live
  mode sends the narrative to the model and typed addresses to Photon.
- `core_cases.json` and `attack_cases.json` are frozen for evaluation only. Never use
  them for tuning or edit files listed in `data/cases/FREEZE.json`.
- The policy PDF is licensed for educational use in this private repository only.
- Runtime data stays in ignored `var/`.

## Limitations

Synthetic data and 30 core cases; one small model; regional modeled weather that
cannot see a single house; READY not reached in the main run; keyword retrieval
misses synonyms; PII and injection detectors miss some unusual inputs; local
single-user prototype, not a hosted service.

## Project documents

[SRS](SRS.md) · [PLAN](PLAN.md) · [HANDOVER](docs/HANDOVER.md) (start here) ·
[CONSTRAINTS](docs/CONSTRAINTS.md) · [DECISIONS](docs/DECISIONS.md) ·
[API](docs/API.md) · [labeling guidelines](docs/labeling_guidelines.md) ·
[PII](docs/PII.md) · [injection defenses](docs/INJECTION_DEFENSES.md) ·
[tracing](docs/TRACING.md) · [work files](docs/work/README.md) ·
[AI use disclosure (draft)](docs/AI_DISCLOSURE.md)

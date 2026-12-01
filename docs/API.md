# Local API and durable run management (F-020)

Phase 4 Chunk 1 wraps the existing workflow services. F-021 now adds the
[local intake UI](INTAKE_UI.md) at `/`; F-022 adds the [progress/evidence UI](PROGRESS_UI.md); F-023 adds [human review/resume/recovery controls](REVIEW_UI.md). Use synthetic claims only. This is a trusted local prototype: it has
loopback/same-origin controls, not a multi-user authentication or hosting system.
Private case detail/result endpoints are for the local operator; use the existing
masked evidence and code-only trace exports when sharing project evidence.

## Install and start

The user approved FastAPI, Uvicorn and python-multipart on 2026-11-16. Their exact
versions and transitive dependencies are recorded in `uv.lock`. No model SDK or
second model has been added. Windows: `uv sync --locked --link-mode copy`;
macOS: `uv sync --locked`. Each teammate keeps their own ignored `.env`.

Safe offline startup in PowerShell uses a separate database:

```powershell
$env:SQLITE_PATH = 'var/api-offline.sqlite3'
$env:UPLOAD_ROOT = 'var/api-offline-uploads'
uv run adjudicator serve --offline
```

Then request `http://127.0.0.1:8000/api/config`. The response explicitly labels
`offline: true`, `model_id: fake-model`, and weather `REPLAYED`. Offline responses
exercise wiring and controls, not course-model quality. Missing weather fixtures
remain unavailable evidence; no live weather fallback is introduced.

On the current Windows machine, Application Control blocks the original unsigned
uv Python launcher. The existing signed-CPython environment is installed from the
same lock; this verified equivalent avoids changing OS security settings:

```powershell
& '.\var\recovery-test-py313\Scripts\python.exe' -m adjudicator.cli serve --offline
```

Live startup is `uv run adjudicator serve`, using the operator's local `.env` and
the course-managed gpt-5-nano configuration. A start/resume requiring new work
returns 503 if live credentials are missing; reading saved state, reviewing,
cancelling and recovery do not need a new model call. HTTP requests cannot supply
keys, model names, endpoints, fake-mode switches, budgets, paths or arbitrary tools.
Do not use `--offline` results as live validation.

Default host/port: 127.0.0.1:8000. `--host` permits only loopback addresses and
`--port` accepts 1–65535. Use one server process per database, without reload or
multiple Uvicorn workers. An OS lock rejects a second coordinator for the same
canonical database. No raw upload, environment, runtime-directory or policy PDF
route is mounted. API docs UI is disabled; the schema is at `/openapi.json`.

## Migration and rollback

Opening a database adds `api_jobs` and its active-case unique index and stamps
SQLite version 4 atomically. Existing case/evidence/execution/trace rows are not
rewritten. Before opening an existing working v3 database, stop its writers and
make a private consistent SQLite backup, including WAL contents through SQLite's
backup API. Do not copy only the main DB file while writers are active. This
feature was tested on isolated databases; the user's working DB was not opened.
Rollback code checkpoint is 33be004 and requires its matching pre-v4 backup or a
separate disposable DB. Never drop tables or change version stamps to downgrade.

## Endpoints

All paths below are relative to `/api`. Financial values retain the existing
Decimal contracts. JSON errors are `{code, message, issues}`. IDs must match the
existing contracts; mutating bodies bind to the path's case, saved version and,
where applicable, action ID. Existing intake/review request schemas still apply.

| Method/path | Purpose and response |
| --- | --- |
| GET `/config` | Nonsecret policy/version, offline/model/weather labels, address lookup mode and upload ceiling |
| POST `/address-lookup` | Live-only `{address}` search (partial input allowed) against Photon (OpenStreetMap). Returns up to five address labels with latitude and longitude, or an empty list. |
| POST `/cases/{case_id}/uploads` | Exactly one multipart `file`; opaque artifact ID, SHA-256 and page count; 201 |
| POST `/cases` | `{claim: ClaimInput, declarations?: PolicyDeclarations}`; 201 CaseState |
| GET `/cases?limit=20&offset=0` | Saved case states; limit 1–100 |
| GET `/cases/{case_id}` | Private typed state, claim, declarations, draft, confirmed invoice and optional scoped artifact metadata |
| POST `/cases/{case_id}/confirm` | PDFConfirmationRequest; saved version/idempotency checks; 200 |
| POST `/cases/{case_id}/investigations` | StartInvestigationRequest; 202 saved job/run references |
| GET `/jobs/{job_id}` | Public job receipt projection; no command, configuration hash or worker identity |
| GET `/cases/{case_id}/runs?limit=20&offset=0` | Saved evidence-run history, mode and result availability |
| GET `/cases/{case_id}/runs/{run_id}/status` | Case version/state, current-run flag, job and operational execution summary |
| GET `/cases/{case_id}/runs/{run_id}/checks` | Scoped check revisions, evidence references and retrieval questions |
| GET `/cases/{case_id}/runs/{run_id}/result` | Validated saved InvestigationResult; pending result returns 409 RESULT_NOT_READY |
| POST `/cases/{case_id}/reviews` | ReviewAction; explicit acceptance, reasoned override or saved evidence request |
| GET `/cases/{case_id}/continuations/{review_action_id}` | Approved child lineage/status; omits private hashes and approved-budget record |
| POST `/cases/{case_id}/resume` | ResumeRequest; 202 with the child run already assigned by saved human approval |
| POST `/cases/{case_id}/recover` | `{case_id, run_id, expected_case_version, action_id}`; no-call recovery of expired/failed execution |
| POST `/cases/{case_id}/cancel` | `{case_id, expected_case_version}`; atomic case/job cancellation |
| GET `/cases/{case_id}/runs/{run_id}/exports/evidence` | Existing validated masked sharing projection |
| GET `/cases/{case_id}/runs/{run_id}/exports/trace` | Existing validated code-only trace projection |

Example start body:

```json
{
  "action_id": "start-synthetic-001",
  "case_id": "synthetic-case-001",
  "expected_case_version": 1,
  "workflow_mode": "ONE_PASS_BASELINE"
}
```

Use the version returned by intake, not a hard-coded 1 after confirmation or
review. FIXED_SEQUENCE_CONTROL and DYNAMIC_ADAPTIVE_WORKFLOW are also accepted;
the latter is the API start default. A response includes `job_id`, `run_id`,
`status_url`, `case_url` and `result_url`. Poll without submitting a new start.

## Queue, restart and concurrency rules

Acceptance and preflight checks share one SQLite transaction. The saved request
hash binds operation/content/case/action. Identical repeats return the original
receipt even after the case advances; changed content with that action conflicts.
Only one QUEUED/RUNNING HTTP job per case and at most 32 active jobs across the
database are accepted. One background worker dispatches outside request and claim
transactions, using its own SQLite connection. HTTP request capacity is eight.

Job statuses: QUEUED, RUNNING, SUCCEEDED, FAILED, CONFLICT, CANCELLED, INTERRUPTED.
SUCCEEDED means the workflow saved a result; it does not mean a claim was approved
or the outcome is READY_FOR_REVIEW. The case normally awaits human review. A
queued start may have a run reference before its execution/evidence row exists;
the accepted job is visible immediately, while run history lists saved runs.

On startup, still-QUEUED work can dispatch after checking the pinned nonsecret
server configuration. Changed model/profile/weather/default limits or policy hash
fail with CONFIG_CHANGED before model client creation. Credentials are neither
saved nor included in this fingerprint; key rotation does not invalidate work.

Previously RUNNING work is never requeued. A saved, validated REVIEW result proves
completion and permits a receipt-only reconciliation. Otherwise it becomes
INTERRUPTED, requiring explicit existing lease recovery once safe. An interrupted
receipt remains historical even after recovery creates a result. The API cannot
override the lease clock, steal a live call, reset limits or declare uncertain
model consumption known. This does not guarantee exactly-once external execution.

Resume preflight reuses the same approval/source/budget validation as `resume_case`
and repeats those checks when the worker claims it. Child counters remain
cumulative and parents immutable. A completed identical CLI resume can be imported
as a completed HTTP receipt with no redispatch. Cancellation updates saved case,
continuation and job state atomically; a late worker cannot overwrite it.

## Boundary and known limits

Host must be loopback. When Origin is present it must exactly match scheme/Host;
cross-origin/null origins are rejected. CLI clients without Origin are permitted.
There is no wildcard CORS. Responses use no-store/nosniff and Uvicorn access logs
are disabled. Exception replies use fixed messages and allowlisted validation
locations, not raw exception text, rejected values, unknown field names or prompts.

JSON bodies are bounded at 1 MiB. Upload request bytes are bounded before multipart
parsing at the configured file maximum plus 64 KiB envelope allowance; storage also
enforces the actual file ceiling (default 10 MiB), signature/page/encryption checks
and existing private file rules. Filenames never choose disk paths. The existing
extractor's low-text/image warnings, gaps and required human confirmation remain;
this feature adds no OCR or claim that low text alone proves a scanned document.

The body buffer and single worker suit a small local course demo. No network
deployment, user isolation, automatic uncertain-call retry, live accuracy claim or
production service availability guarantee is added. Native macOS verification and
Phase 5 comparative evaluation remain pending. The installed Starlette test client
warns that its existing httpx compatibility path is deprecated; HTTP integration
passes without adding the unapproved alternative dependency.

Verification uses synthetic contracts and generated PDFs, injected fake clients,
replayed weather, simultaneous requests, real OS process exits/restarts and a real
loopback Uvicorn server. No frozen core/attack workflows or live APIs are needed.


## F-022 additive discovery projections

GET `/api/cases/{case_id}/jobs?limit=20&offset=0` returns api-v1, case_id,
items/limit/offset/has_more plus active (QUEUED/RUNNING or null) independently of
that page. Limit 1–100; offset >=0. Missing case is 404. It reconciles proven saved
completion only; it never dispatches/replays/reclaims. No private command body,
request hash, worker identity or configuration fingerprint is exposed.
ApiJobResponse gains optional workflow_mode for original INVESTIGATE receipts
(null on RESUME); run results remain authoritative for recorded continuation mode.
Run execution status gains nullable stop_reason from its saved budget. A normal
review boundary can have no budget-stop reason; result/case reasons remain
separate, not inferred. No DB migration or dependency changes.

## Development-case picker (F-032)

Read-only, never saves or runs anything:

- GET `/api/dev-cases`: `[{source_case_id, input_mode}]` for the 12 cases in
  `data/cases/dev_cases.json`. Empty when the file is absent or its policy differs.
- GET `/api/dev-cases/{source_case_id}`: `{source_case_id, claim, declarations}` with
  only claim/declaration fields. Labels, rationales, arithmetic truth, expected
  invoices and weather fixture keys are never returned. Unknown IDs (including
  CORE/ATK) return 404.
- GET `/api/dev-cases/{source_case_id}/invoice.pdf`: the case's own PDF bytes for the
  two PDF cases; the dataset reference must resolve directly inside `data/cases/pdf`.

The browser then uses the normal upload, `/api/cases` and confirmation endpoints.

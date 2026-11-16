# F-020: Phase 4 Chunk 1 — local API and durable run management

Status: IMPLEMENTED AND VERIFIED; user approved checkpoint commit/push on 2026-11-16
Branch: feature/phase4-api-run-management · Base/rollback: 33be004 (PR #10 merged)
Requirements: PLAN 4A/4E, SRS FR01–13/15/18 and SEC01–05.

## Scope

Wrap existing typed services with a local FastAPI boundary. Submit structured/PDF
claims and confirmations, list/load private cases, start/poll investigations, read
results/checks/exports, apply human review, queue child resume, explicitly recover
or cancel. Long work returns 202 and saved job/run refs. No client budgets, paths,
model credentials, arbitrary tools or fake-mode request override.

Use an additive SQLite v4 durable HTTP job queue and bounded local worker(s).
Duplicate requests bind to canonical hashes; one active job per case. Queued jobs
can survive restart; claimed interrupted jobs never replay automatically. Reconcile
completed saved results without repeating calls, otherwise require explicit existing
lease recovery. Pin server configuration without saving secrets. One local server
process owns each DB through an OS lock; separate SQLite connections per request/
worker. Trace/execution fences remain authoritative, including cancellation races.

Local host/origin and body-size controls, typed sanitized errors, no raw-file/static
routes or prompt/key/execution-journal exposure. UI work is the next chunk. All
verification is offline/synthetic with injected fake clients/replayed weather.

## Dependency approval and implementation

The user explicitly approved FastAPI/Uvicorn/python-multipart on 2026-11-16.
Added and locked FastAPI 0.163.1, Uvicorn 0.54.0, python-multipart 0.0.33 and their
resolved transitive dependencies; original packages retain their locked versions.
Installed into the existing permitted signed-CPython test environment, preserving
the blocked original launcher and OS security settings. No additional test/runtime
dependency was added to suppress the Starlette/httpx deprecation warning.

Added typed API requests/errors/private job and public receipt envelopes; additive
v4 schema; canonical replay receipts; atomic active-case/capacity bounds; one
background worker with pinned nonsecret configuration and OS process ownership.
Startup resumes only unclaimed queue rows, reconciles proven saved results, and
marks unproven claimed jobs INTERRUPTED without external replay. Cancellation
wins over late returns. Client factories/transports close after execution.

HTTP wraps intake/upload/confirmation, saved case detail/listing, asynchronous
investigation/resume, job/run status/results/checks/history, human review, saved
continuation, explicit recovery/cancellation, and existing evidence/trace exports.
Shared resume preflight is factored from the existing service with the same
validation; worker rechecks before dispatch. Completed CLI resume replay can gain
a completed HTTP receipt without I/O. Local host/origin checks, pre-parser byte
bounds, finite request/job capacity, fixed error messages and allowlisted error
locations protect the boundary. No raw file routes or key/command exposure.

CLI startup is `adjudicator serve [--offline] [--host loopback] [--port N]`.
Offline mode explicitly uses fake-model/replayed weather; live mode uses only
server course configuration and requires its key for new work. See docs/API.md.
No UI is included; the next chunk handles claim input.

## Verification

Initial foundation: eight focused tests passed. HTTP lifecycle and stress checks
include PDF confirmation/idempotency, opaque malicious filename, foreign artifact,
blocked-model 202/poll/cancel race, simultaneous duplicate starts, bounded queue,
forbidden authority overrides, privacy canaries, origin/host/media/body limits,
queued cancellation/restart and completed CLI-resume import. Real subprocess
faults during model dispatch and after saved result prove no automatic replay and
safe receipt reconciliation. The crash fixture shortens trusted dispatch deadlines
so real lease expiry can be tested promptly; the HTTP caller cannot set them.
A real Uvicorn loopback process also submits, dispatches, polls and reads review
state in offline mode. Transport ownership/cleanup and runner restart are checked.

First full regression: **1066 passed, two existing Windows file-symlink privilege
skips, one Starlette/httpx compatibility warning in 117.68s**. Separate real-server
smoke: **one passed in 6.15s**. Final full regression including that smoke and cleanup checks: **1069 passed,
two existing Windows skips, one compatibility deprecation warning in 117.74s**.
`uv lock --check` and tracked whitespace check passed. All 21 frozen hashes match;
data/ diff is empty, with pre-existing working-tree data flags preserved.
The first sandboxed test invocation could not access pytest's existing private
temporary directory; tests were rerun with normal native permissions. A crash
fixture initially requested an unsupported sub-second lease, then verified the
actual minimum/dispatch deadline rules without changing production safeguards.

No paid/live calls, frozen evaluation workflows, user working-DB migration,
staging, commits or pushes. Existing two symlink privilege skips and native macOS
verification remain unchanged. API controls and synthetic fake-mode tests do not
establish live model quality, production security or multi-user isolation.


## Final authorized checkpoint review · 2026-11-16

Fetched GitHub main and confirmed this branch contains it (33be004). Read the
exact new API/boundary/worker/storage contracts and core-service refactor. Two
additional stress probes verify HTTP cannot steal a live worker or set a recovery
clock, and a database exception after queue insertion rolls back the whole
acceptance without creating an execution/client. Both passed; no application
rework was needed. Final focused API suite: **37 passed, one existing test-client
compatibility deprecation warning in 16.58s**. Earlier full suite remains **1069
passed, two existing Windows skips in 117.74s**; only tests/docs changed afterward.
Lock consistency, whitespace, frozen hashes and explicit staging exclusions are
checked before the approved commit/push. No real environment/runtime files or
frozen-data flags belong in the checkpoint. The user handles PR creation/merge.

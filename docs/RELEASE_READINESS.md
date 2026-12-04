# Phase 4 local integration and release readiness (F-024)

Branch: feature/phase4-integration-release. Base: a2f1540 / merged review PR #14.
This is a local release candidate, not a declaration that live quality/security
or all platforms have been validated. No public hosting or new dependencies.

## Clean checkout and first run

1. Clone the private repository with your own authorized GitHub account. Fetch
   main before starting work; preserve any uncommitted changes. Use Python >=3.12
   and the repository's existing uv.lock. Do not copy another teammate's .env.
2. Install the locked environment: Windows `uv sync --locked --link-mode copy`;
   macOS `uv sync --locked`. The private policy source and its SHA-256 binding
   must match configs/policy_manifest.json. Startup validates the bound index.
3. Run `uv run python scripts/check_local_release.py` from the checkout. It does
   not require a key. Expect a one-line PASS with nine check groups and a new
   report path under var/release-checks/check-*. No existing test DB is reset.
4. Inspect report.json and its limitations. sample_trace.json is a code-only
   sanitized example for that synthetic run; server.log and the SQLite/uploads
   remain private ignored test artifacts. Do not publish policy excerpts.
5. For interactive offline UI, choose distinct private paths in your shell:

```powershell
$env:SQLITE_PATH = 'var/demo-offline/claims.sqlite3'
$env:UPLOAD_ROOT = 'var/demo-offline/uploads'
uv run adjudicator serve --offline
```

```bash
SQLITE_PATH=var/demo-offline/claims.sqlite3 UPLOAD_ROOT=var/demo-offline/uploads uv run adjudicator serve --offline
```

Open http://127.0.0.1:8000/. New synthetic example -> save or upload a synthetic
text PDF -> explicitly confirm the draft -> Investigation & evidence -> explicitly
start -> inspect checks/result/sources -> Human review. To demonstrate continuation,
request context-only evidence, reload saved approval, add new synthetic context,
then explicitly resume. Inspect the original parent and cumulative child counters.
Accept or override with a reason; a triage completion is not a payment decision.

On this Windows machine the uv-created Python launcher is blocked by Application
Control. The already prepared allowed signed interpreter runs the same installed
lock: `var/recovery-test-py313/Scripts/python.exe`. For local verification use it
instead of `uv run python`, or `-m adjudicator.cli serve --offline` instead of
`uv run adjudicator serve`. Do not disable OS protection or assume this ignored
machine-specific environment exists on another teammate's clone.

Live startup omits --offline and uses your own ignored .env derived from
.env.example, with the instructor-provided gpt-5-nano endpoint/model. Use a separate
live-development DB and synthetic cases. Never put a key in chat, commands, traces
or commits. The release gate bypasses inherited proxies, rejects redirects, explicitly empties the child key, pins a loopback
unusable endpoint, test profile, REPLAYED weather and fresh storage; inherited live
configuration cannot turn it into a paid run. It never modifies .env.

## What the automated real-server gate proves

The standard-library script launches the real CLI/Uvicorn server on loopback,
uses actual HTTP (including multipart bytes), requires a unique post-bind readiness
receipt from its own CLI child, and terminates/restarts only its own
child process, and writes a finite JSON report. Every invocation gets a new
ignored test directory; it reads only a standalone synthetic contract fixture
and a generated test PDF, never core/attack/dev benchmark cases or labels.

| Check group | Expected boundary |
| --- | --- |
| Startup/assets/privacy | All eight literal assets served with CSP; .env/policy PDF routes absent; foreign Origin rejected |
| Invalid intake | 422 and no partially saved case |
| Structured investigation | Explicit start; identical retry yields same job; missing policy conditions remain NEEDS_INFORMATION |
| Sharing projections | Masked evidence and code-only trace contracts; private keys/request bodies absent; trace sample saved privately |
| Human approval/restart | Stale review rejected; queued approval and version survive actual server restart; no automatic dispatch |
| Resume/completion | One approved child; original counters/replan cumulative; immutable parent; repeated accept/resume returns existing receipt |
| PDF path | Actual multipart upload; start blocked before confirmation; identical confirmation idempotent; explicitly starts only afterward |
| Inconsistency/cancel | Original 999999.00 synthetic statement retained and material MISMATCH flagged; cancel closes queued approval without rewriting result |
| Missing weather | Missing committed fixture is ERROR/REPLAYED, with unresolved triage and no live-source fallback |

Reports identify Python version, build revision and synthetic offline provenance.
A failed report keeps completed check names and a bounded error code/message;
raw HTTP bodies/prompts/environment never go into the report. The script's output
is wiring evidence, not model-quality or timing/cost measurements. The build
revision may be the parent commit while the feature is uncommitted; record the
actual frozen commit before Phase 5. The script itself is not the evaluation harness.

## Interface and failure acceptance evidence

Existing browser/API tests and the F-020–F-023 work records additionally cover:
unsupported/scanned/oversized PDFs, exact-value validation and correction notes,
missing fields, lost post-commit responses, no auto-start on reload, active queued
jobs before execution exists, scoped historical selection, check/source rendering,
unknown usage, cancellation fences, expired/failing worker recovery with no replay,
50-click bursts, stale/duplicate/concurrent review and draft/confirmation lifetime.
UI text is rendered as text, never executable narrative/quote/reason markup.
Real browser evidence is in INTAKE_UI.md, PROGRESS_UI.md and REVIEW_UI.md; manual
controls were verified when those features were built. No new screen is added here.

If a tool/model fails, inspect the saved state and open checks; do not invent a
confident outcome. Unknown mutation reply -> retry the same action. Stale version
-> refresh and inspect before preparing a new action. Queued approval -> explicitly
resume or cancel. Interrupted worker -> wait for server-owned lease expiry or
saved failure, then explicitly recover; recovery never repeats uncertain calls.
Unknown usage/budgets/security signals can block further automation while keeping
human review available. Do not grant an arbitrary tool or reset original limits.

## Fresh test state and defects

The gate creates a new directory rather than erasing old results. For a fresh
manual demo, stop its server and choose another SQLite/upload directory. Keep old
artifacts for audit. Never delete/reset a working DB, reuse frozen case IDs for
prompt tuning, or copy a live database while its WAL writer is running. See
Back up private data before any cleanup; this document authorizes no deletion.

Release blockers: incorrect arithmetic, unsupported material findings, unauthorized
actions, review/confirmation bypass, lost durable state, unmasked secrets/PII or
unlabeled live/replayed data. Capture a reproducible synthetic case, stop calling
that path release-ready and fix it before evaluation. Cosmetic refinements remain
separate from these control failures. No blocker is waived by a passing smoke run.

## Acceptance still requiring team evidence

- Another teammate must follow this clean-checkout guide and record platform,
  revision, report path and missing steps. Native macOS remains unverified.
- Live gpt-5-nano end-to-end observations, grounding/triage quality and resource
  measurements belong to controlled development/Phase 5, not this fake-model gate.
- Development-case picker/import and design polish remain assigned team follow-ups.
  Current UI example is independent; saved cases come from SQLite.
- Full frozen three-mode evaluation, 15 attacks/PII/recovery metrics, run metadata,
  report/PPT/demo and final independent reproduction remain Phase 5 work.

Phase 4 automated/local acceptance can pass while these items stay explicitly
pending. Do not describe a pending teammate/macOS/live check as completed.


## Local verification record (2026-11-16)

Full offline suite: **1081 passed, 2 existing Windows file-symlink skips, 1 existing
Starlette/httpx compatibility warning, 161.01 seconds**. New isolation/failure
cleanup tests pass. The full-suite gate report check-k4vj7grk has all nine groups
PASS and a code-only sample_trace.json. Frozen hashes (21) unchanged, no paid/live
or frozen benchmark workflows. Application code stays at merged a2f1540; F-024 QA/
documentation is not committed yet. Native macOS, second teammate and live-quality
acceptance remain pending as listed above.


## Final stress hardening

Three simultaneous gate invocations each passed all nine groups on distinct test
DBs and retained their own report/trace. New tests deliberately occupy the chosen
port with another valid offline server: startup fails without borrowing its health
response or creating claims there, and cleanup leaves that server running.
The unchanged production CLI runs through a QA-only Uvicorn post-bind hook that
writes a unique per-start private readiness receipt; no probe route or product
change. Restarts require a fresh nonce. Gate HTTP uses a proxy-free opener and
rejects redirects before contacting another destination; inherited broken proxy
settings cannot reroute or break the gate. Tests also inject a failed assertion
and verify owned-child cleanup. No paid/source network calls or user DB writes.

## Final publication check (2026-11-16)

Post-hardening full offline suite: **1083 passed, 2 existing Windows skips, 1 existing
Starlette/httpx warning in 159.26 seconds**. All four targeted gate tests and all
three concurrent nine-group gates passed. No owned gate child processes remain;
21 frozen hashes match. User authorized commit/push after these checks; PR merge
still requires separate authorization. Include QA/planning docs, exclude .env and
private runtime artifacts. Native macOS/independent teammate/live evaluation remain
explicitly pending; no product code/dependency change or paid workflow run.

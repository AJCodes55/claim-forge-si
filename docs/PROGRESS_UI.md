# Progress and evidence UI (F-022)

Local checkpoint on `feature/phase4-progress-evidence-ui`, based on merged intake
PR #12 / 5d0ebde. User authorized the final stress pass and checkpoint commit; push this completed
feature under the standing handoff agreement. PR merge remains a user action. UI styling is an
initial functional screen; design polish and dataset import remain deferred to
teammates (TEAM_FOLLOWUPS.md). Human review/resume/recovery controls are F-023.

## Try it safely

Start the existing local API with `uv run adjudicator serve --offline` and a
separate ignored SQLITE_PATH/UPLOAD_ROOT, as described in API.md. Open its root
page, load the synthetic example, save it, then choose **Investigation & evidence**.
Choose a mode and explicitly start. Offline mode says fake-model and REPLAYED;
these outputs verify wiring, not live accuracy. Live startup uses each operator's
ignored .env and the course-managed gpt-5-nano only. No new dependency is required.

The sample form is independent of data/cases files. Saved claims and job receipts
come from the configured SQLite database. No dataset is imported automatically.

## Behavior and boundaries

- Three finite modes use server limits, saved invoice and policy. No editable
  budgets/model/endpoints/paths or automatic starts. Refresh and bookmarks only
  inspect saved work. The fragment carries case/run/job references, not claim data.
- A new case-scoped paginated jobs read discovers QUEUED receipts even before an
  execution/evidence row exists. Its active field is independent of history pages.
  Queue labels are distinct from the case's VALIDATED intake state.
- Poll serially with bounded backoff; pause hidden views/documents and stop for
  terminal/interrupted jobs or after five failed refreshes. Manual refresh can
  reconnect. Abort and generation fences discard late reads after case/run changes.
  Back/forward-cache restore resumes visible reads without dispatch.
- Unknown start/cancel replies retain the original body/action/version in memory.
  Only explicit retry resends it. Duplicate clicks cannot create a second action.
  Reload loses that transient retry reference but discovers saved jobs; it never
  repeats the start. Leaving uncertain work does not cancel it.
- Separate case/job/execution state, historical versus current run, stop reason,
  check revisions and original counters/limits. Pending/unknown usage is retained,
  not shown as zero. Timing is a saved checkpoint; no estimated completion percent
  or cost/pricing promise. Output reservations are not a total-token hard ceiling.
- Render the saved code-decided recommendation separately from any recorded human
  decision. Findings show quote/page/section/policy/version and distinguish source
  location from semantic support. Unsupported proposed findings remain unresolved
  limitations rather than validated findings. READY means ready for human review.
- Render exact server money strings, expected/stated differences and arithmetic
  limitations. Weather includes provenance, units, missing hours and regional-data
  limits; unavailable weather does not mean no wind or fraud.
- Evidence cards and explicit downloads reuse masked evidence and code-only trace
  exports. Verify export format/source packet lineage before attaching evidence.
  No raw file mount, private call payload, prompt, hidden reasoning or unsafe HTML.
  Source packet hash is lineage, not a seal of transformed exported content.
  Policy text remains private educational material; download is not publication.

## Verification (2026-11-16)

Full offline Python regression: **1078 passed, 2 skipped, 1 warning** in 120.10 s.
The two existing Windows file-symlink privilege skips and Starlette/httpx
compatibility warning remain; no OS protection or dependency was changed.
Native macOS verification is pending. Node: 37 intake checks plus **21 progress
checks** (also run by Python). The four new Python checks cover queued discovery,
case scope, pagination/active receipts and terminal reconciliation without calls.
Wheel contains index/styles plus all four ES modules; no runtime/private data.
All 21 frozen source hashes match, no frozen workflows run and no paid calls made.

Real browser: ordinary fake start/result/reload, exact arithmetic and source cards;
controlled 12-second fake responses with lost post-commit start/cancel acknowledgements;
same-request retries leave one job per case and one cancelled model call with
INTERRUPTED_UNKNOWN/reservations retained after the late response. A second case
was discovered QUEUED before any execution row existed. Fixed-control result shows
REPLAYED wind context; a proposed coverage quote remains UNKNOWN/unresolved (no
manufactured semantic support). Invalid paired bookmarks disable mutations.
Mobile 375px and desktop 1280px layouts have no document horizontal overflow;
no captured browser warnings/errors. Sanitized trace downloaded explicitly.
Ignored proof: var/progress-preview/progress-desktop.jpg. Manual QA helper:
`python tests/ui/serve_progress.py --lost-acks --delay 12` on a separate test DB.
It never imports into production and always uses synthetic fake-model replies.

## Remaining limits

Live quality/latency/cost evaluation, successful grounded live findings, native
macOS, complete human review/continuation and the final integration gate are not
established by this checkpoint. Existing export masking can classify a policy
`policy@version` reference as an email placeholder; page/section/evidence ID remain
available. Do not bypass masking to recover that string in a shared export.

Final pre-commit stress pass: 50-click bursts for start/retry/cancel/retry kept
one job and original request identities; 30 out-of-order obsolete reads including
errors left the final case unchanged. 21 progress Node checks and 39 affected
Python tests passed (one existing warning). No production change after the full
1078-pass suite. Temporary QA servers stopped; offline user preview refreshed on
127.0.0.1:8765. No live/paid model calls.

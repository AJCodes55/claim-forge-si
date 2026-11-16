# F-022: Phase 4 Chunk 3 — progress and evidence UI

Status: IMPLEMENTED AND VERIFIED; user authorized checkpoint commit after final stress pass
Branch: feature/phase4-progress-evidence-ui
Base/rollback: 5d0ebde (intake PR #12 merged, contains a81949c)
Requirements: PLAN 4C plus start/cancel/read-only integration of 4A/4E; SRS FR13/FR15/FR18.

## Scope

Add an explicit investigation view alongside preserved intake. Start a selected
workflow mode only from confirmed VALIDATED intake, show the server's model/weather
mode, and reuse the same action/body after an unknown start response. Discover
queued jobs even before an execution row exists; reload saved case/run/job pointers
without dispatch. Poll serially with bounded delays/backoff, stop on terminal or
hidden views, and fence stale responses after case/run switches. No fabricated
progress percentage, elapsed-human-wait charge or reset of original budgets.

Display current versus historical run, execution/job/case state separately,
required-check revisions, pending calls/reservations, counters/known limits/unknown
usage, stop/failure reason and explicit cancel for the current active run. Show
saved recommendations separately from any human decision; findings/policy quote
location versus semantic support, exact expected/stated arithmetic, and weather
provenance/limitations. Scoped masked evidence and code-only trace downloads reuse
existing services; never expose prompts, hidden reasoning, private packet keys or
raw call journals. No raw file mount, external asset or frontend dependency.

Human triage review/override/request-more/resume/recovery controls follow in F-023.
Existing case dataset integration remains deferred to teammates (TEAM_FOLLOWUPS).
Only synthetic offline tests/fixtures; no paid/live model calls or frozen workflow
runs. User approved the final stress pass and checkpoint commit on 2026-11-16; the
completed-feature push follows the standing agreement. No PR merge authorized.

## Verification plan

API discovery scope and queued-job restart; JavaScript operation identity,
generation fencing, invalid foreign references, no dispatch on bind/reload,
unknown-start replay, cancellation races, pagination and terminal polling. Browser
normal and controlled failure/delay paths, source rendering/exports and responsive
layout, plus full offline regressions and package checks.

## Completed and evidence

Implementation and operating details: docs/PROGRESS_UI.md. Added packaged state
machine/rendering modules, literal routes, case-scoped queued-job history read,
optional receipt workflow mode and saved execution stop reason. No DB schema or
new dependencies. Test-only fault server remains separate from production.

1078 Python checks passed, 2 existing Windows skips and 1 existing warning (120.10 s);
37 intake + 21 progress Node checks. Browser normal/delayed/lost-ack flows,
reload/queued discovery/invalid bookmarks/source/weather/cancel and two responsive
breakpoints passed. One job per synthetic case; cancelled call remains unknown.
Wheel assets verified; all 21 frozen hashes match and frozen content diff is empty.
No live/paid or frozen workflow runs. Screenshot and test DBs stay ignored in var/.

## Handoff / rollback

Next: F-023 valid-state human review, reasoned override, request-more approval,
explicit resume/recovery with original version/action/budget semantics. Keep
TEAM_FOLLOWUPS dataset importer/design work separate. Native macOS and live quality
remain unverified. Rollback base 5d0ebde; code/optional projections only, SQLite v4
unchanged. Checkpoint commit/push authorized; PR merge remains a user action.

Final stress pass: all 21 progress Node checks pass, including 50-click bursts
across lost start/cancel acknowledgements and 30 reverse-ordered obsolete reads
(success/errors). One job/original action identities retained; final case stays
unchanged. Affected Python regressions: 39 passed, existing warning only. No new
production changes after the 1078-pass full regression. No new dependencies.

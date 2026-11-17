# F-028: verified PDF review snapshot consumption

Status: VERIFIED CHECKPOINT; publication approved after final stress verification.
Branch: feature/phase5-reviewed-pdf-runner. Base/rollback: 9db7a2c (merged PR #18).
Plan/SRS: Phase 5A/5B source preparation, FR14, SEC05 and common comparison inputs.

Add optional review workspace to fake development runner; validate same current
protocol/input/source/draft/review/action/invoice bindings before dispatch. Copy a
consistent read-only review DB snapshot and verified original PDF bytes into a new
comparison intake, retaining artifact/version/security lineage without re-extraction,
re-confirmation or mutation of the original. Missing/pending confirmations stay
BLOCKED, invalid supplied checkpoints FAILED with no PDF model dispatch. Three
modes retain exact shared prepared packets and isolated mutable ledgers/budgets.
Test only synthetic development submissions; no agent human attestations or held-out
workflows. No live client, dependency/schema migration, frozen source edits or
silent old-build rebinding. Capture review provenance and all failures in reports.


## Focused verification

57 tests passed in 130.42 s: 14 new reviewed-PDF runner integration checks, nine
existing runner checks and 34 review checks. Synthetic test confirmations enable
36/36 development mode results; one confirmed PDF retains 33 saved / three blocked.
Original review DBs retain one confirmed invoice, zero evidence runs and valid
review status. Mode packet JSON is identical per source; original artifact/version,
confirmed invoice, extraction security signals and receipt hashes are preserved.
Pending reviews create no comparison intake. Tampered invoice/receipt/upload or
missing receipt fails all three PDF tasks with no dispatch. Wrong protocol and
frozen selection reject; forged status exports cannot authorize work. Interrupted
clone verification fails without replay; uploaded byte reads are bounded to 10 MB.
No actual human review or frozen/live workflow dispatch. Full regression running.


Reviewer-facing CLI verified with no human confirmations:
protocol-925ga2c8 / pdf-review-gs8yznji -> dry-run-3eh1cbka/report.json, under
ignored var/evaluation. Planned 36, saved 30, blocked six, failed zero; explicitly
fake/replayed with quality_metrics false. Existing pypdf xref recovery warnings
occur while extracting the two fixture PDFs; no source edits. All 21 frozen hashes
match. No environment/dependency/application files changed or staged. Setup copy/
verification and human input preparation are outside active engine counters and
must be separately disclosed in any future measured comparison.

Full offline regression after integration: 1173 passed, two existing Windows skips,
one existing Starlette/httpx warning in 325.68 s. No source changes after that run.
No files staged, committed or pushed. Actual human confirmations, live quota,
frozen/live executor and final approved-input freeze remain pending.


## Final stress review (2026-11-17)

Fresh fetch confirms origin/main is included and no existing feature PR. Added
persisted PDF byte verification and four regressions for destination corruption,
concurrent source edit during backup, unrelated source cases and disk-write failure.
All 18 PDF integration tests passed in 51.30 s. Source edits after read snapshot
creation do not alter the validated copied invoice; invalid/partial copies never
dispatch a PDF model. No human confirmations, live or frozen workflow runs.
User approved commit/push after these checks. Final full regression after the
persisted-copy guard: 1177 passed, two existing Windows skips, one existing
Starlette/httpx warning in 338.19 s. No source changes followed this run.
All 21 frozen hashes unchanged; environment and private runtime files excluded.

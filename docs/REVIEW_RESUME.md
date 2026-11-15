# Human review and bounded resume (F-017)

The human requests more evidence at the saved review gate. A separate explicit
`resume` invocation performs one linked child execution. Nothing runs in the
background, and review prose cannot select tools or change authoritative inputs.

## Interface and transaction boundaries

`ReviewAction` retains case/run/version, reviewer, timestamp and action identity.
For REQUEST_MORE_EVIDENCE, optional `followup_checks` accepts only the six required
check names: omitted/null derives a plan from saved unresolved checks; `[]` selects
context-only reassessment. SATISFIED checks cannot be selected for repeat execution.
The application atomically verifies remaining budgets and saves the review receipt,
case transition and private QUEUED ContinuationRecord. Accept/override still complete
review through existing validated transitions. A duplicate identical action returns
its historical response; it does not move the current child back to its parent.

`ResumeRequest` accepts action_id, case_id, parent_run_id, review_action_id,
expected_case_version and optional additional_context (nonblank, at most 2000 chars).
No budgets, URLs, coordinates, policy paths or arbitrary tools are accepted. A new
transaction verifies the saved approval hash, invoice/packet/version, parent receipts
and exact cumulative allowance; verifies the original private input digest and
workflow mode; claims the deterministic child run; copies scoped
source evidence/checks/receipts; appends unverified human context and historical
parent findings; reserves one replan; and saves the lease plus resume receipt.
Required source operations must fit before claiming. Context-only work needs actual
new text. Source I/O and model calls occur outside that transaction, using the
existing fenced durable reservations and original global limits.

Only code-defined policy queries and saved structured location/time reach adapters.
Missing policy passages may be fetched with the bound index. Missing weather may
use the existing bounded transient retry. Completed source checks are retained.
Semantic coverage/exclusion proofs are reassessed against the current facts rather
than copied as current proof. Original results, checks and audits remain unchanged
in their parent namespace. Human statements never amend invoices/declarations or
replace the original narrative guard for M3; use existing amendment flows for
new authoritative invoice versions.

## Budgets, restart and safety

Tool attempts, model calls, replans, tokens/reservations and active time are
cumulative across ancestry. Waiting for a human does not consume active time.
Unknown usage, pending calls/output reservations, exhausted allowance or security
signals block approval/dispatch; approval cannot reset limits. Partial results still
reach review when an in-flight continuation exhausts its remaining allowance.

Queued work survives restart. Identical completed resume returns the saved child
result. A claimed running/interrupted action cannot redispatch; use `recover` after
lease expiry or a released failure. Recovery returns to review without external
I/O and closes the continuation as DONE. Cancellation closes queued/running requests
and fences late worker replies. A genuine older queued review can be upgraded only
with its original action hash, exact current version and existing durable budget;
legacy missing budgets or an original input digest require manual handling.
The digest must have been captured at original execution, not invented at resume.
Changed claim fields (including exact time/location), result/counter disagreement,
and inconsistent completed usage/reservation receipts reject new work. This is
saved-state integrity checking, not authentication against an attacker who can
rewrite all private database records.

Human text and late source evidence pass injection screening before tools/model
calls. Late identities are discovered privately for each actual prompt/export,
using the sealed packet's original masking key for stable placeholders. Supported
contextual identities also mask bare repetitions in that view. Canonical evidence
stays private and unchanged; existing basic-PII misses remain. Semantic audits bind
the exact human evidence IDs and payload hash. Overlarge verifier context stays
UNKNOWN instead of truncating it. No real-data or comprehensive detection guarantee.

## CLI

Save a REQUEST_MORE_EVIDENCE ReviewAction JSON, then:

```bash
uv run adjudicator review review.json
uv run adjudicator continuation-state --case-id CASE-ID --review-action-id review-more-001
uv run adjudicator resume resume.json --weather-mode REPLAYED
```

Example resume.json (substitute the actual case version from the review response):

```json
{
  "action_id": "resume-action-001",
  "case_id": "CASE-ID",
  "parent_run_id": "RUN-ID",
  "review_action_id": "review-more-001",
  "expected_case_version": 4,
  "additional_context": "Synthetic inspector observed freshly lifted shingles."
}
```

The default index comes from the configured policy manifest and is checked against
parent policy/version/source provenance. `--no-policy-index` is an explicit fixture
or saved-context-only option; it cannot execute approved policy retrieval.
`--fake-model` replaces the model only; always select REPLAYED for offline weather.
Fake CLI responses report zero billed tokens; they provide no quality evidence.
`continuation-state` excludes budget snapshots and private request hashes. Case
state, raw results, SQLite and requests remain private; share only masked exports.

## Comparison, migration and limits

Shared child exports add parent/review lineage, cumulative-accounting notice and
run-local counter deltas. Human continuations are not initial benchmark runs, even
when descended from ONE_PASS_BASELINE. Initial baseline stays one recommendation
and no semantic checker; human baseline children retain that no-checker limitation.
Never include child runs as extra independent cases in three-mode comparisons.

SQLite user_version 2 adds continuation_requests without rewriting old evidence.
Current code reads versions 0/1 and migrates transactionally; old v1 application code
rejects v2. Back up the private DB before upgrading. Rolling back code to fa15caf
requires restoring the corresponding pre-v2 backup or a separate disposable DB;
never drop continuation tables or alter the stamp in a live DB to force compatibility.

Verification is synthetic/offline, with real subprocess exits at factory, pending
model and post-candidate boundaries, blocked-call concurrency, cancellation, immutable
parents, cumulative ancestry, stale/tampered approval, privacy, malicious text and CLI.
See F-017 for final command/results. Native macOS, live course-model quality/cost,
full comparative evaluation and comprehensive sanitized event tracing remain pending.
The second stress pass independently mutates stored input/accounting/receipts and
injects transaction failures; final counts are recorded in F-017.
This is explicit synchronous local execution, not an automatic job queue, exactly-once
external delivery or a production claims system.

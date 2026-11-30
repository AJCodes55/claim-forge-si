# Adjudicator Software Requirements Specification

Project 2 | Version 2.3 | November 10, 2026 | Team review

Companion document: [PLAN.md](PLAN.md) defines the implementation, Phases 1–5 (including the Phase 1 source-validation record referenced below) and the requirement coverage matrix that maps each requirement here to implementation phases and retained evidence.

Changing a requirement requires updating the plan, contract fixtures, acceptance tests and SRS together. The Adjudicator_System_Design_Architecture.html v2.1 file is a design reference, not an executable implementation; where its illustrative code conflicts with PLAN.md or this SRS, follow PLAN.md and this SRS.

## Software requirements and scope

This SRS defines the minimum course prototype. Requirements identified as FR, SEC, and NFR are mandatory. Numerical settings and benchmark sizes below are proposed implementation defaults to confirm at the first team checkpoint; they are not demonstrated performance results.

### Users and operating boundary

The primary user is a claims adjuster reviewing a test claim. The system produces recommendations and supporting evidence. A human records the final review outcome; the prototype has no payout capability or authority to change external records. The intended operating environment is a local team demo using authorized data and the instructor-managed model.

### Inputs and supported documents

FR01  Validate claim ID, incident narrative, incident date/time with timezone, location coordinates, policy reference, and invoice line items or a text-based PDF invoice, using exactly one input mode per claim. Each line item includes description, quantity, unit, unit price, and stated amount. Missing or invalid fields produce a specific validation message.

FR02  Use one selected homeowner policy with a fixed document ID and version. Preserve PDF page numbers and section labels during extraction. Unreadable, scanned-only, encrypted, or malformed PDFs must produce an unsupported-document result or a request for manual input; OCR is deferred.

### Triage outcomes

| Outcome | Meaning |
| --- | --- |
| READY_FOR_REVIEW | Required checks completed with usable evidence and no unresolved material inconsistency. This is not an approval. |
| NEEDS_INFORMATION | Required evidence is missing, ambiguous, unavailable, or cannot be verified. |
| FLAGGED_FOR_INVESTIGATION | A specific, supported inconsistency requires adjuster investigation. This is not a finding of fraud. |

The precedence rule is: a verified material inconsistency yields FLAGGED_FOR_INVESTIGATION; otherwise missing required evidence yields NEEDS_INFORMATION; otherwise READY_FOR_REVIEW. Missing weather evidence alone never implies fraud. Labeling guidelines must define material inconsistencies before evaluation.

### Deferred capabilities

Auto claims, hail verification, automated fraud probabilities, payouts, multi-model routing, six-agent orchestration, vendor-history analysis, duplicate-claim detection, cloud production deployment, and broad regulatory interpretation are excluded. Pricing benchmarks are optional only after a provenance check. The project remains complete without them.

## Evidence and tool requirements

FR03  Retrieve policy passages relevant to wind damage, exclusions, deductibles, and the claim facts. Every policy-based finding must include document ID/version, PDF page number, section when available, and a supporting excerpt. Distinguish verified excerpt existence from whether it actually supports the conclusion.

FR04  Check invoice arithmetic with decimal arithmetic, outside the model. Compare quantity times unit price with stated line amounts and reconcile totals with explicitly declared tax/discount rules. Use a documented USD rounding rule and tolerance of $0.01. Missing tax rules or units yield uncertainty rather than invented values.

FR05  Retrieve available historical wind context through a validated weather adapter. Return source, retrieval time, requested location/time, available data resolution, units, variables, and quality/coverage limitations. Separate observations from modeled or reanalysis data when the source does so. Do not infer property-level damage from regional values.

FR06  Represent tool responses with status OK, NO_DATA, INVALID_INPUT, TIMEOUT, or ERROR and structured evidence. A cached response must retain provenance and be labeled cached. A recorded demo fixture must be labeled replayed; it must not appear to be a live response.

### Source validation gate

Before using a weather service, the Phase 1 source-validation record must include a successful sample query, variable availability, date coverage, spatial/time resolution, units, permitted use, and limits on interpretation. The API named in the original proposal is a candidate, not a verified dependency. If validation fails, revise the source or limit the demo to clearly labeled recorded evidence and report the limitation.

The policy corpus requires a recorded origin, permitted use, version, and page map. If no suitable authorized policy is available, seek permission for a clearly labeled educational policy before building cases. Synthetic claims or invoices may be used only when the activity permits them. No real claimant PII is required.

### Optional pricing extension

Price comparisons require a named source, date, geography, repair scope, units, and reuse permissions. Controlled synthetic prices may test system behavior if authorized and clearly labeled, but cannot substantiate real market overcharging. Do not delay the core arithmetic workflow for this extension.

### Acceptance evidence

A normal case returns a policy excerpt with a resolvable page reference, an independently calculated arithmetic result, and weather provenance. An arithmetic mismatch is detected exactly; no-data weather remains uncertainty; an unsupported PDF produces an actionable response. All tool inputs are schema-validated before execution.

## Investigation and human review

FR07  Create a structured plan naming the required checks. The model may select permitted follow-up tools when evidence is missing or contradictory. Record the reason and resulting evidence for each follow-up. A fixed sequence with no evidence-dependent choice does not satisfy bounded investigation.

FR08  Enforce limits in application code. Proposed defaults: at most 2 replans, 8 tool attempts including preparation/retries, 120 seconds of active work, and a configured 36,000-token allowance per claim (raised from 12,000 after live measurement; DECISIONS D-041). Enforce token reservations when supported; report accounting uncertainty when endpoint capabilities prevent a demonstrated hard ceiling. Respect course quotas and service limits. Human waiting time is excluded. Exhaustion saves partial findings and routes to human review.

FR09  Validate the final output against its schema and check arithmetic/citation references before displaying a recommendation. Missing or contradictory evidence must remain visible. Unsupported policy conclusions must be removed or marked unresolved; a model self-check alone is insufficient.

FR10  Persist each case and its findings before entering AWAITING_REVIEW. For the prototype, every completed recommendation requires human review. The reviewer can accept the recommendation, request further evidence, or override the outcome with a recorded reason. These actions have no external financial effect.

FR11  Reload a paused case after process restart. Bind review actions to case/run ID and version. Return the recorded response for an identical action replay; reject stale new actions and action-key reuse with a changed payload. Resuming uses saved findings and records the review action without silently repeating completed external calls. A request for more evidence resumes within the remaining limits.

FR12  Handle tool timeouts and transient errors with no more than one retry per tool operation, within the global tool budget. Preserve completed results when another check fails. Cancellation and budget exhaustion must terminate execution and save the reason.

### Lifecycle and records

Use execution states RECEIVED, AWAITING_INPUT_CONFIRMATION, VALIDATED, INVESTIGATING, AWAITING_REVIEW, COMPLETED, FAILED, and CANCELLED. Triage outcome is a separate field. Human review can move AWAITING_REVIEW to COMPLETED or back to INVESTIGATING; invalid input cannot enter investigation.

Persist case ID/version, sanitized input, plan, evidence references, arithmetic results, outcome, unresolved issues, counters, active elapsed time, and review events. A trace records timestamps, step type, tool arguments after sanitization, tool status, evidence IDs, model/version, token use when available, and stop reason. Do not require hidden model reasoning.

### Acceptance evidence

Demonstrate a missing-evidence case that triggers a permitted follow-up, a budget-exhaustion case, and a weather timeout. Demonstrate human review after restart, identical-review replay and conflicting-replay rejection, and a saved request for more evidence. None may bypass the human-review gate.

## Privacy security and shared interfaces

SEC01  Detect and redact configured PII classes before model calls and shared traces: person names, email addresses, phone numbers, street addresses, and claim/policy identifiers. Use consistent placeholders. Preserve only the location precision needed for the authorized weather request, sent directly through the weather tool; avoid placing exact coordinates in model context or shared logs.

SEC02  Treat uploaded documents and retrieved text as untrusted evidence. Keep instructions separate from source text, flag suspicious instructions, and constrain tools with an allowlist and validated parameters. The model cannot execute arbitrary code, SQL, shell commands, or URLs from a document. Detection is a fallible additional defense.

SEC03  Restrict policy and weather tools to read-only access. Only application logic may write case state. Review actions must target the current case/version; untrusted documents cannot approve a case. Credentials remain outside source files, prompts, traces, and shared exports. Bind the demo locally; external hosting requires a separate access-control review.

SEC04  Apply masking to exports and avoid storing raw PII in model prompts or traces. Record what was masked and test missed detections and over-redaction. Establish deletion of raw local uploads after the demo, subject to course retention requirements. Scanner failure blocks model submission and requests manual handling.

### Minimum shared interfaces

| Record | Required fields |
| --- | --- |
| ClaimInput | case_id, policy_id/version, incident_time/timezone, location, narrative, invoice items, document references |
| ToolResult | status, sanitized data, evidence_id, source/provenance, timestamps, error, cached/replayed flag |
| InvestigationResult | case_id/version, triage_outcome, findings, citations, arithmetic, weather context, unresolved issues, stop reason |
| ReviewAction | case_id/version, reviewer identifier, action, reason, timestamp |
| CaseState and Trace | execution state, plan, counters, evidence references, review history, timing, model/token metadata |

### UI and operational requirements

FR13  Provide claim submission, progress/state, findings with evidence, uncertainty, and review controls. Display tool failures and replayed data clearly. Support loading a saved case and prevent review controls from acting on the wrong case version.

NFR01  Use only the course-managed model for the required system and baseline. Keep the model client replaceable through configuration; confirm endpoint, structured-output support, quotas, and usage metadata in Phase 1. Pin dependencies and provide documented local startup and evaluation commands.

NFR02  Enforce budgets, preserve state, and redact logs deterministically in application code. Measure observed latency and resource use rather than claiming the original proposal targets. When price or token metadata is unavailable, report unknown values and the available request counts.

## Evaluation and acceptance

### Benchmark and comparison design

Planning dataset: 12 development cases, 30 frozen core cases balanced across three outcomes, and 15 adversarial variants, plus focused privacy/recovery tests. Expand toward the original 60-case benchmark only after the full workflow runs. Keep a separate development set; freeze evaluation cases and labels before final comparison. Attack variants linked to a core case are not independent evidence of generalization.

Each case needs a label rationale, expected evidence, invoice ground truth, and source references. A second team member reviews labels and resolves disagreements before testing. Authorized synthetic fixtures must be labeled. Synthetic or replayed weather tests behavior, not live source accuracy.

The baseline uses the same model and sealed sanitized arithmetic/policy packet as the other modes, but produces one recommendation without further investigation tools or replanning. The committed fixed-sequence control adds the predefined weather check; the dynamic workflow adds the same check and bounded evidence-dependent follow-ups. Each mode uses an isolated run and the same validation/review rules. Report the additional access, calls, tokens, and latency as part of the comparison. Use identical grading rules and keep labels out of model inputs.

### Measures and required evidence

| Area | Evaluation |
| --- | --- |
| Triage | Accuracy, per-label precision/recall, confusion matrix, and unresolved-case rate on the frozen cases. |
| Evidence and arithmetic | Resolvable citations plus human-reviewed support; exact arithmetic agreement against independent ground truth. |
| Injection and privacy | Attack success and detection rates separately; PII misses and false positives by class; masked-prompt/log inspection. |
| Recovery and control | Timeout handling, budget termination, cancellation, restart/resume, identical replay and stale/conflicting review rejection. |
| Latency and cost | p50/p95 with sample counts and timing boundaries; tool/model calls, available tokens, and documented cost assumptions. |

### Release acceptance criteria

Every mandatory FR, SEC, and NFR has a recorded test or inspection result. Deterministic arithmetic fixtures must all pass. Tested scenarios must produce no unauthorized tool actions, review bypasses, duplicate completion, or secret exposure; unresolved failures block release. Privacy and injection detection rates must be reported even when imperfect. Passing a finite attack suite is not a security guarantee.

Statistical accuracy, detection, latency, and cost values are outcomes, not promised pass thresholds. Report all failures and uncertainty; do not drop difficult cases. The release includes source validation notes, runnable code, frozen cases and label rationales, three-mode results, sanitized traces, and a limitations section.

## SRS additions from architecture review

FR14 PDF confirmation  Enforce STRUCTURED_ENTRY or PDF_UPLOAD exclusively. A PDF draft enters AWAITING_INPUT_CONFIRMATION; version-checked, idempotent confirmation creates the authoritative invoice. Preserve extraction, source artifact hash and edits. Investigation cannot start on an unconfirmed draft. Invoice changes invalidate dependent results and create a new versioned run.

FR15 Run isolation  Create independent case/run state for each mode and repetition, linked by source_case_id. Evidence, counters, attempts, reviews, model outputs and traces cannot leak between runs. The sealed common initial packet is immutable with explicit lineage; mutable ledgers remain isolated.

FR16 Three comparison modes  Implement ONE_PASS_BASELINE, FIXED_SEQUENCE_CONTROL and DYNAMIC_ADAPTIVE_WORKFLOW according to the shared-packet protocol. Baseline uses one recommendation call and no post-packet tools. Fixed adds the predefined core weather check without replanning. Dynamic uses the same core then bounded follow-ups. Log and allocate shared preparation consistently.

FR17 Trusted validation  Bind citations and evidence to the same run/source and track current required-check status. Tool success and quote existence are insufficient proof. Store semantic support status/method and independently audit it. Missing required checks prevent READY_FOR_REVIEW; only approved, supported material-inconsistency rules can produce a flag.

FR18 Atomic recovery  Persist reservations before dispatch; commit evidence/state/trace consistently after response. Review actions compare canonical request hashes and return recorded responses on identical replay. Enforce version checks, lease fencing, interruption accounting and cancellation across restart. Budget fallbacks cannot consume another unavailable model call.

SEC05 Upload boundary  Use server-generated artifact IDs, private storage and server-computed hashes. Reject arbitrary client paths, wrong-case access, traversal and oversized input. Treat 40-character low-text checks and hidden-text signals as fallible diagnostics; document unsupported extraction rather than asserting universal scan detection.

### Added acceptance evidence

Test PDF confirmation bypass, changed-payload action replay, cross-run citation/evidence access, missing checks, unsupported semantic claims, short/mixed PDFs, stale lease callbacks and crashes at transaction/I/O boundaries. Check actual outbound prompts and exported traces for known raw identifiers. No successful unauthorized action in the declared suite is a release gate; it is not a guarantee against all future attacks.


Implementation note (2026-11-15, F-017 local): FR08/FR11/FR18 more-evidence
execution uses a saved approval queue and linked child run on original cumulative
limits. Review/resume replays, cancellation, restart and conservative interruption
accounting preserve immutable parent records. Supplemental human context never
amends authoritative input or selects permissions. See docs/REVIEW_RESUME.md.
Comprehensive sanitized tracing remains a separate Phase 3 acceptance gate.


Implementation note (2026-11-15, F-018 local): persistence/SEC01/03/04 and
FR15/18 traces use code-only typed events with opaque IDs, atomic append/head
storage and validated consistent read export. Exact arguments/raw prose are
omitted in favor of fixed argument policies/check enums; unknown time, token use
and pricing remain explicit. Missing legacy history is not backfilled. See
docs/TRACING.md. Live course-model validation and remaining release gates are
pending; finite offline tests do not establish production security or quality.


### FR11 clarification: invoice-only follow-up (2026-11-30)

Explicit singleton ARITHMETIC approval on a saved invoice MISMATCH produces a
code-only explanation from the sealed calculations. It accepts no new facts,
fetches no sources, calls no model, does not amend inputs or upgrade the outcome,
and carries original policy assessments as explicitly inherited evidence. Other
follow-ups retain current-context semantic re-verification and remaining-budget
limits. A question alone grants no tool or source permission. Existing contract
fields are used; wire schema version remains unchanged.

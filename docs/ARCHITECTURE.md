# Architecture map

The shape of the system, not implementation detail. Full design: `Adjudicator_System_Design_Architecture.html`; requirements: `SRS.md`; build order: `PLAN.md`. Call-level detail: `docs/FLOW.md`.

## Purpose

Local prototype that triages wind-related roof-damage claims into READY_FOR_REVIEW, NEEDS_INFORMATION or FLAGGED_FOR_INVESTIGATION, with every finding tied to evidence. A human decides; the system recommends. Three workflow modes are compared on the same frozen cases.

## Modules (`src/adjudicator/`)

| Module | Responsibility | Status |
| --- | --- | --- |
| `contracts/` | Versioned Pydantic schemas and enums shared by everything | Done |
| `settings.py` | Environment config (`.env`), secret handling | Done |
| `ingestion/` | PDF upload boundary, extraction draft, confirmation state machine | Done |
| `storage/db.py` | SQLite connection and transactions | Done (Phase 3 extends) |
| `tools/arithmetic.py` | Deterministic invoice checks (Decimal, cents) | Done |
| `tools/weather.py` | Open-Meteo adapter with LIVE/CACHED/REPLAYED provenance | Done |
| `llm/client.py` | Course model client + fake client for tests | Done |
| `workflows/baseline.py` | Evidence packet, ONE_PASS_BASELINE, outcome precedence, mode entry point | Done; other modes stubbed |
| `retrieval/policy.py` | Hash-checked, page-aware fixed-policy extraction and bounded keyword search | Done (2A) |
| `retrieval/questions.py` | Fixed-topic questions prioritized from synthetic sanitized claim facts, bounded excerpts and explicit gaps | Done (2C) |
| `storage/checks.py` | Persistent required checks, immutable revisions, attempt replay and supersession | Done (2C); check completion rules remain later Phase 2 work |
| `storage/ledger.py` | Immutable case/run-scoped source evidence, sealed packet lineage, separately saved results | Done (2B), with assessment guards (2D) |
| `verification/policy.py` | Actual-source citation locations and optional bounded semantic assessment | Done (2D); model judgments remain fallible |
| `verification/service.py`, `storage/assessments.py` | Persist scoped assessment audits; remove unverified policy conclusions from final results | Done (2D) |
| `security/evidence.py`, `storage/exports.py` | Versioned bounded model views and explicit scoped shared export; private sources preserved | Done (2E); synthetic only |
| `workflows/states.py` | Explicit trusted transition allowlist reused by intake and investigation | Done (2F) |
| `workflows/investigation.py` | Confirmed-input mode service, atomic persisted review gate and explicit human review | Done (2F/2G); human-review resumption remains later |
| `workflows/engine.py` | Shared three modes, core weather and finite evidence-dependent retrieval/clarification rules | Done (2G); global budgets/stops remain later |
| `storage/decisions.py` | Immutable scoped action/gap records, separate from factual evidence | Done (2G) |
| `workflows/budget.py` | One run allowance: tool/replan/model reservations, shrinking deadlines, unknown-usage stop | Phase 2H |
| `verification/service.py` | Registry-driven outcome gate, M1 rule finding | Phase 2I |
| `investigation.cancel_case` | User cancellation that late work cannot overrule | Phase 2J |
| `intake.load_declarations` + `ev_decl` | Declarations saved at submission; code checks for period/deductible and M2 | Phase 2I |
| `verification/service._complete_semantic_checks` | Citation checker completes coverage/exclusions; M3 | Phase 2I |
| sanitizer, recovery, tracing (planned) | Full PII detection, resumable state, observability | Phase 3 |
| UI + eval harness (planned) | Application boundary, review screens, comparative evaluation | Phase 4–5 |

## Data movement

```mermaid
flowchart LR
    U[Claim input: structured or PDF] --> I[ingestion: validate / upload / confirm]
    I --> DB[(SQLite: cases, artifacts, confirmed invoices, actions)]
    DB --> P[build_packet: sealed EvidencePacket]
    A[tools/arithmetic] --> P
    R[fixed-policy extraction and keyword retrieval] --> P
    P --> L[(SQLite: run-scoped evidence ledger)]
    L --> C[Initialize required-check registry]
    C --> M{run_mode}
    M --> B[ONE_PASS_BASELINE: 1 model call]
    M -.-> FS[FIXED_SEQUENCE_CONTROL: Phase 2]
    M -.-> DA[DYNAMIC_ADAPTIVE_WORKFLOW: Phase 2, uses weather tool]
    W[tools/weather] -.-> DA
    B --> V[Citation/source validation and support audit]
    V --> O[decide_outcome in trusted code]
    O --> RES[InvestigationResult: SQLite + var/runs/]
```

## Trust boundaries

1. Claim narratives, invoice text and PDF text are **untrusted**: wrapped in `<evidence>` tags, never turned into instructions or tool arguments.
2. The model only proposes; `decide_outcome` applies approved rules.
3. A PDF invoice becomes authoritative only through human confirmation (`investigation_inputs`).
4. Secrets live only in `.env` and `SecretStr`; never in prompts, traces or exports.
5. Ledger and required-check reads require case and run IDs. Preparation evidence is copied into each run; its sealed packet stays unchanged. Saved model findings are separate from source/tool evidence. ID resolution proves scope/existence, not semantic support.
6. Required-check history is append-only. Updates require the expected current revision; historical replay never changes the latest state. Retrieval text cannot mark a policy check SATISFIED; a supported narrow assertion also does not complete the whole check.
7. Model citation proposals supply only evidence ID and quote. Application code reconstructs metadata and verifies location against the actual index and run ledger. Interpretation audits are separate from factual evidence; claimed verification requires a matching saved assessment. The baseline has no extra semantic call and retains UNKNOWN support as unresolved.

## Data assets

`data/policies/` (fixed policy), `configs/policy_manifest.json` (its hash and key pages), `data/weather_fixtures/` (recorded responses for replay), `data/cases/` (labeled sets + `FREEZE.json`), `var/` (private runtime: db, uploads, runs, cache; gitignored).

## Evidence privacy boundary (Phase 2E)

Separate `EvidenceMaskingMetadata` and `SharedEvidenceExport` contracts preserve existing packet/result serialization. Private reconstruction metadata lives only in the sealed preparation audit; model/export projections omit it. Canonical ledger records and quotes remain original. Outbound baseline and optional verifier evidence use stable per-packet placeholders. Unique masked quote spans resolve back to the cited original before location checks; ambiguous/fabricated tokens fail closed. Legacy packets still load and verify seals but need fresh preparation before dispatch/export. Bounded configured identifiers and contact patterns do not provide production privacy guarantees; full Phase 3 detection remains required.

## Execution lifecycle (Phase 2F)

The existing `cases.state_json` is authoritative; no competing execution table or new contract fields were added. `workflows.states.transition` validates a fresh state against the eight-state allowlist. Intake creates RECEIVED inside its submission transaction, then VALIDATED or AWAITING_INPUT_CONFIRMATION. Amendments clear obsolete active run snapshots while retaining invoice/review history and immutable ledger records.

The callable investigation service takes a case/run and expected case version, resolves confirmed input, prepares a packet, then claims INVESTIGATING with optimistic version checks. External calls never hold a database transaction. The trusted result is saved with AWAITING_REVIEW in one transaction only while the same run/version still owns the case. Human `review_case` actions alone complete/override or request follow-up, using the existing idempotent actions store. The old recommendation remains immutable. Request-more-evidence records the transition/question; adaptive execution and durable worker recovery remain later work.

## Shared modes and decisions (Phase 2G)

The original sealed preparation packet is common lineage for every mode, never expanded or resealed. The engine leaves baseline sealed-only. Fixed/dynamic append weather to their isolated ledger; dynamic inspects actual missing source questions and arithmetic/weather gaps, then makes one finite trusted rule pass. New policy context uses the same indexed policy/version/declared source hash and cumulative excerpt allowance. The recommender receives an independent scoped evidence/question view, restoring citations against those sources while retaining the original packet hash. Core weather arguments come only from trusted structured intake, not document/model prose.

WorkflowDecision is a separate additive contract/table. Gap/action records are application interpretation, not factual evidence; scope/replay/evidence bindings validate on save and reload. Shared export adds masked decisions; CaseState.plan keeps readable action summaries. Model judgments never grant permissions, and retrieval never satisfies a semantic policy check. Direct engine callers must supply trusted ClaimInput since exact coordinates intentionally are not sealed into the model packet; the service supplies saved intake. Human-review resumption, budgets, full outcome enforcement and crash recovery remain later work.

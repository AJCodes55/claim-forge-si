# Work files: one per feature or bug

Each file traces one piece of work start to finish so anyone (human or AI) can pick it up cold. Name: `F-NNN-short-name.md` (feature) or `B-NNN-short-name.md` (bug). Never delete; set Status to DONE or ABANDONED.

## Index

| ID | Title | Status |
| --- | --- | --- |
| [F-001](F-001-pdf-intake-gate.md) | PDF invoice upload and confirmation gate | DONE |
| [F-002](F-002-labeled-dataset.md) | Labeled dev/core/attack cases and freeze | DONE |
| [F-003](F-003-policy-index.md) | Phase 2A policy extraction and index | DONE |
| [F-004](F-004-phase1-closeout.md) | Phase 1 closeout: weather terms, model caps, tax semantics | DONE |
| [F-005](F-005-evidence-ledger.md) | Phase 2B persistent evidence ledger | DONE |
| [F-006](F-006-required-checks.md) | Phase 2C targeted retrieval and required checks | DONE |
| [F-007](F-007-citation-verification.md) | Phase 2D source citations and support assessments | DONE (local commit only) |
| [F-008](F-008-evidence-safety.md) | Phase 2E versioned evidence views and scoped shared export | DONE (local commit only) |
| [F-009](F-009-execution-states.md) | Phase 2F explicit execution states and saved human review gate | DONE (local commit only) |
| [F-010](F-010-adaptive-choices.md) | Phase 2G shared modes and evidence-dependent choices | DONE (local commit only) |
| [F-011](F-011-budget-enforcement.md) | Phase 2H application-enforced investigation budgets | DONE (local commit only) |
| [F-012](F-012-validation-and-stops.md) | Phase 2I outcome gate (partial) and 2J retries/cancellation | DONE |
| [F-013](F-013-policy-rules.md) | Phase 2I declarations, citation checker, M2/M3 | DONE (local commit only) |
| [F-014](F-014-pii-handling.md) | Phase 3 basic PII boundaries and labeled evaluation | MERGED in PR #5 |
| [B-001](B-001-weather-cache-mislabel.md) | Weather cache miss labeled CACHED | DONE |

| [B-002](B-002-windows-compatibility.md) | Windows timezone, private uploads and exact frozen bytes | MERGED in PR #5 |

| [F-015](F-015-injection-defenses.md) | Phase 3 injection boundaries and independent permission checks | MERGED in PR #6 |

| [F-016](F-016-durable-recovery.md) | Durable budgets, fences and interruption recovery | MERGED in PR #7 |

| [F-017](F-017-review-resume.md) | Human-authorized bounded review/resume | MERGED in PR #8 |

| [F-018](F-018-sanitized-tracing.md) | Sanitized persistent event traces | MERGED in PR #9 |

| [F-019](F-019-live-validation.md) | Controlled live course-model smoke and weather screening precision | DONE; VERIFIED CHECKPOINT PUSH AUTHORIZED |

## Template

```markdown
# F-NNN: title

Status: SCOPED | IN PROGRESS | BLOCKED | DONE | ABANDONED
Owner: who Â· Started: date Â· Rollback point: commit (git rev-parse --short HEAD before starting)
Plan reference: PLAN.md section / SRS requirement

## Scope (or: how the bug was found)
What and why; what is explicitly out of scope.

## Steps
1. [ ] step, with files touched

## Tried
- what was tried, what happened, why it was kept or dropped

## Verification
Commands run and their actual results (test counts, outputs).

## Pick-up notes
Exactly where to resume; open questions.
```

## Evaluation review checkpoint

- [F-027](F-027-pdf-review-checkpoints.md): source-bound PDF review checkpoints; verified local tooling, actual human reviews pending.

- [F-028](F-028-reviewed-pdf-runner.md): verified PDF snapshot consumption in the development runner; verified checkpoint, user approved publication after stress checks.

- [F-029](F-029-results-contract.md): shared saved-results contract, synthetic examples and analysis handoff; verified local checkpoint, publication pending.

- [F-030](F-030-evaluation-analysis.md): offline metrics, blind CSV grading templates and rater agreement; verified locally, not yet merged.

- [F-033](F-033-exclusion-clause-guide.md): follow-up exclusion clause guide, development runs only; done, no outcome change.

- [F-032](F-032-dev-case-picker.md): development-case picker in the intake UI; verified locally.

- [F-036](F-036-ui-demo-clarity.md): clearer UI, preserved approval controls and development-case walkthrough; verified local checkpoint, no commit/push authorized.

- [F-031](F-031-controlled-executor.md): controlled course executor, session allowances/recovery and v1 exports; verified local checkpoint, publication pending.

- [F-037](F-037-followup-scope.md): explicit invoice-only clarification, inherited proof preservation and budget-stop explanations; local, not committed.

- [F-038](F-038-demo-presentation.md): navy and cobalt demo UI, shorter copy, and a more prominent recommendation.

- [F-039](F-039-incident-date-time.md) adds incident date, time and time zone controls.

- [F-040](F-040-start-page-new-claim.md) adds a separate New claim section to the start page.

- [F-041](F-041-property-address.md) adds offline synthetic address lookup to claim intake.
- [F-042](F-042-address-autocomplete.md) shows live US address suggestions while typing (Photon).
- [F-043](F-043-simpler-findings.md) removes per-finding source details and the Exports section from results.
- [F-044](F-044-invoice-gap-visible.md) names unexplained invoice gaps on the result card.
- [F-045](F-045-copy-claim.md) adds Copy to new claim for saved claims.
- [F-046](F-046-real-sample-addresses.md) labels sample locations with nearby real public addresses.
- [F-047](F-047-hide-synthetic-marker.md) hides the SYNTHETIC: marker in sample stories.
- [F-048](F-048-run-fields-source-modal.md) removes run selector fields and opens source references in a modal.

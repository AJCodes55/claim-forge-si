# F-037: Explicit follow-up scope and invoice clarification

Status: VERIFIED CHECKPOINT, publication authorized 2026-11-30. Started 2026-11-30.
Branch: feature/ui-demo-clarity. Rollback base: 70ebec3; preserve F-036 edits.
Current instruction: publish this checkpoint; no PR merge authorized. No new live model calls for verification.

Problem: AUTO selected unresolved policy exclusions for an invoice question.
The subsequent child exhausted cumulative tokens after resetting policy proofs.
The UI then described an empty partial result as a policy flag despite saved M1.

Plan: require a human-selected scope in the UI. Existing ARITHMETIC enum alone
means deterministic clarification of a saved MISMATCH, not an invoice amendment,
model instruction or permission to fetch sources. Confirmed child reuses saved
Decimal calculations, preserves parent policy check state and immutable assessment audits as inherited
(no fresh semantic assessment), retains the flag, and makes no model/source calls.
Other scopes use existing explicit unsatisfied checks or context-only approval.
Budgets, security screening, version guards and immutable parent records remain.
Legacy AUTO receipts keep their existing meaning. No schema fields are added.

Verify: no cross-topic selection; no invoice-only mixed plan or consistent-invoice
shortcut; parent immutability; zero model/tool calls; idempotency; inherited
checks; budget/security blocking; partial M1 explanation; UI confirmation scope.
Existing benchmark results remain attributed to their frozen builds.


Final verification: full stable offline suite **1317 passed, 2 existing Windows
skips, 1 existing Starlette warning**, 310.37 seconds (var/f037-full.log).
Release gate **PASS, 9 groups**, var/release-checks/check-2yta92wj/report.json.
Browser verified an isolated backup of the real synthetic six-check parent:
approval states invoice-only, resume makes no model/source calls, all six statuses
and original semantic audit timestamps survive inheritance, output gives
600/555/45 and asks for external explanation, reload retains the result. Original
live run was read only; its token-exhausted partial result now has accurate UI
copy. Idle live server restarted on port 8001 with saved database preserved;
no paid calls. Work remains local, uncommitted and unpushed. Baseline file's
legacy CRLF line endings retained after the full run; no semantic edit followed.

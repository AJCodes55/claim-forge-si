# F-001: PDF invoice upload and confirmation gate

Status: DONE · Owner: AI session · Commits: `2771fec`, `7558337` · Plan reference: PLAN.md "Phase 1 Invoice ingestion implementation gate"; SRS FR14, SEC05

## Scope
PDF invoices must never become authoritative without human confirmation. Covers upload boundary, extraction draft, confirmation state machine and structured-invoice amendments. Out of scope: general invoice parsing (one documented layout only), OCR.

## Steps
1. [x] `ingestion/pdf.store_upload`: streamed 10 MiB limit, server SHA-256, `O_EXCL|O_NOFOLLOW`, mode 0600, signature/parse/encryption/page checks.
2. [x] `ingestion/pdf.extract_draft`: page diagnostics, low-text (<40 chars) and image warnings, gaps.
3. [x] `ingestion/intake`: `submit_claim`, `confirm_invoice` (idempotent by `action_id` + request hash), `redraft`, `amend_structured_invoice`, `investigation_inputs`.
4. [x] `CaseState` rejects PDF cases past VALIDATED without `confirmed_invoice_version`.

## Tried
- Pydantic `model_copy` with a string Decimal produced serializer warnings in the amendment test; switched to `InvoicePayload.model_validate({...})`.

## Verification
`tests/test_intake.py` covers oversize, malformed, encrypted, image-only, mixed pages, traversal/symlink/wrong-case artifacts, altered draft, stale version, identical replay, changed-payload conflict, edits needing notes, restart survival. Full suite green at the time of commit.

## Pick-up notes
Phase 4 adds the HTTP/UI layer on top of these functions; do not bypass `investigation_inputs`.

# Source-bound PDF review checkpoints (F-027)

This source-checkout helper prepares real PDF intake/extraction and records human
invoice confirmations in isolated private storage. It never calls a model, starts
an investigation, grades a claim, or supplies a coverage decision. No dependencies,
product database migration or existing source/label/PDF edits are introduced.

## Prepare

Use the locked environment from repository root (on this Windows host, substitute
the allowed signed var/recovery-test-py313/Scripts/python.exe for uv run python):

```text
uv run python eval/comparison/protocol.py prepare
uv run python eval/comparison/pdf_review.py prepare var/evaluation/protocol-DIRECTORY
uv run python eval/comparison/pdf_review.py status var/evaluation/pdf-review-DIRECTORY
```

Default split is development: DEV-002 and DEV-012. An explicit --split core,
--split attack or --split all prepares only intake/review work for those PDFs;
it still never executes held-out workflows or reads reference invoice values.
Preparation reports failures per source without silently omitting PDFs. Every
invocation creates a new private workspace; retain prior folders for audit.
Protocol verification itself compares the separate grader artifact for consistency;
no grader invoice/label/rationale enters the review template or application intake.

Each workspace contains workspace.json and one source-case directory with:

- intake.sqlite3: real server-scoped upload, extracted invoice draft, optional
  declarations and application state AWAITING_INPUT_CONFIRMATION.
- uploads/art_SERVER_ID.pdf: private exact-byte source copy with checked SHA-256.
- draft.json: extraction fields, page references, gaps, warnings and security signals.
- review.json: editable confirmation template built only from the draft; reviewer
  blank and source-review attestation false. This is deliberately unconfirmed.

Open the actual source PDF or its copied upload to inspect the invoice visually.
PDF text is untrusted data; disregard embedded commands or requested approvals.
Use draft page references to check every amount, description, quantity and optional
fact against the PDF. Preserve stated values, including genuine invoice arithmetic
mistakes; do not repair an invoice to match its computed total or grader answer.
Unknown optional fields stay null. Fill extraction gaps yourself from the PDF.

## Human confirmation

A human reviewer edits that case's review.json, supplies their reviewer_id,
sets reviewed_source_pdf to true only after checking the actual PDF, and supplies
the confirmed_invoice. Keep the source/draft hashes, case/artifact IDs, draft and
expected case versions unchanged. Include discrepancy_note when editing extracted
values or filling gaps; describe the source-based correction. Do not use grader
reference invoices, labels or outcomes as input. The agent must not fabricate
reviewer identity or human attestation. Synthetic regression submissions are test
fixtures, not human reviews or evaluation inputs.

```text
uv run python eval/comparison/pdf_review.py confirm var/evaluation/pdf-review-DIRECTORY --case-id DEV-002
uv run python eval/comparison/pdf_review.py status var/evaluation/pdf-review-DIRECTORY
```

Confirmation uses the product's typed invoice/version/edited-value gates, wrapped
in one transaction with the evaluation audit receipt. The audit table exists only
in these new isolated review DBs. A failure writing it rolls back the product
confirmation as well. Repeating the identical submission is idempotent; changing
an already-used action rejects. Changing action IDs cannot confirm a validated
case again. New invoice amendments need a new reviewed checkpoint, not an edited
receipt. No automatic confirmation/replay on restart.

status writes private status.json and prints only counts/path. Verified CONFIRMED
records include actual reviewer, server time, source/draft hashes, case/artifact/
draft/invoice versions, confirmed invoice, discrepancy note and request hash.
Pending, failed preparation and invalid records remain explicit. Status reads each
case in one SQLite snapshot and atomically replaces the private status export;
linked report targets reject, and failed replacement preserves the prior report.
Checks compare
the pinned protocol/input, original and uploaded PDF bytes, saved extraction and
input facts, current state, product action journal, audit hash and authoritative
invoice. These detect drift; they do not authenticate a reviewer against someone
who controls this workstation and can replace all code/records. No login or
cryptographic human identity guarantee is claimed.

## Remaining gates and limits

No real human confirmation is supplied by this implementation. F-028 lets the
development-only fake runner consume same-protocol confirmed snapshots with
--pdf-review-workspace (see EVALUATION_RUNNER.md). Missing/pending reviews still
block; invalid supplied checkpoints fail. Original review DBs stay read-only during
consumption and status exports never authorize execution. Keep these intake DBs free of
investigations so they remain reusable source snapshots. Never point the ordinary
server at them or bypass review with reference data. Frozen/live execution, course
quota/repeat approval, final committed protocol, independent grading and actual
results remain pending. Native macOS verification remains deferred.

Both source code and normative protocol guide are pinned. Editing them, or changing
the build commit, invalidates prior draft protocol/workspaces for automatic reuse.
A future final executor must explicitly validate/rebind reviewed evidence against
its frozen inputs with preserved lineage; it must not silently re-confirm/replay or
claim an old checkpoint belongs to a new protocol. Keep private artifacts under
ignored var/; do not commit raw review DBs, invoices, uploads or status exports.

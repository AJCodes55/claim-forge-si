# F-003: Phase 2A policy extraction and index

Status: DONE · Owner: Codex · Started: 2026-11-11 · Rollback point: `0ae5cef` · Plan reference: PLAN.md 2A, 2C (retrieval set); SRS FR03

## Scope
Replace the 2 synthetic policy chunks with chunks extracted from `data/policies/ho3_sample_policy_v1.pdf`, plus a simple local retriever. Out of scope: embeddings, reranking (only if measured retrieval misses justify them), citation verification (2D), evidence ledger (2B).

## Steps
1. [x] Extract 22 pages with page index; flag pages with too little text instead of indexing them. Confirm the owner-password flag does not block extraction.
2. [x] Chunk by policy section heading; keep exclusions/deductible with enough adjacent context. Chunk IDs stable across runs.
3. [x] Simple keyword retriever (no new dependency without asking).
4. [x] Retrieval test set (~8 queries) using `configs/policy_manifest.json` key pages: coverage p8, wear and tear p9, Windstorm Or Hail p10, Neglect/workmanship p12, policy period p15, deductible p3, plus one irrelevant and one missing-passage query.
5. [x] Wire baseline to real chunks; run once on the 12 dev cases (live model, ~40K tokens) and record results here.

## Tried
- CLI tests first reproduced the old behavior: default packet had no real policy, a missing manifest still produced a run, and retrieval provenance could not be passed (3 failed, 1 passed). Retrieval tests first failed on the missing module.
- A scope test caught Section II's clause I matching the words "section i". Fixed by inspecting structured section labels for every initial passage.
- A raw-source substring test caught copyright-margin removal joining noncontiguous text on p1. Extraction now trims the leading margin and trailing SAMPLE only; every chunk is a contiguous source-page excerpt after whitespace normalization.
- The sandbox blocked course-model networking. The first attempt preserved MODEL_UNAVAILABLE results in local `var/phase2a-dev-20261111-sandbox/`; the planned live pass was rerun with network permission.

## Verification
- `uv run pytest -q` (offline, no dependency sync, bytecode/cache writes disabled) → **298 passed**. Includes 18 extraction/retrieval tests and 6 CLI integration tests.
- Fixed source: 22 pages, 106 stable chunks, zero low-text pages. Initial packet: 9 chunks / 9,128 characters, pages 3, 8, 9, 10, 12, 15; no Section II passages. Every chunk is at most 2,200 characters.
- Query cases cover dwelling coverage, wear/tear, personal-property windstorm, neglect, workmanship, deductible, policy period, irrelevant and absent passages. Checks include hash/page-count failures, encrypted PDFs, low-text pages, policy mismatch and source-page existence.
- Packet serialization/reload retains the seal, source hash, extraction version, fixed queries and selected chunk IDs. Default CLI uses real retrieval; explicit fixture overrides and empty-result gaps remain supported.
- Code/Python/security reviews: no remaining actionable findings. Dependency audit attempted with `python -m pip_audit`; unavailable (`No module named pip_audit`). No dependencies or lockfile changed.
- Live development pass: 12/12 synthetic dev cases, served model `gpt-5-nano-2025-08-07`, 92,800 reported total tokens, 317,802 ms summed active model/run time. Seven responses passed schema parsing, five produced MODEL_INVALID_OUTPUT; one parsed response had an unknown evidence ID and its finding was dropped. Six outcomes matched labels; this is **not** frozen-evaluation accuracy or evidence of full SRS compliance. All failures were retained. No per-case retry or prompt tuning was performed. This exceeds the rough ~40K token estimate in the original scope. Monetary cost is unknown.
- Only synthetic dev inputs entered the model; PDF cases passed upload/draft confirmation. No labels, declarations ground truth or frozen cases were sent to it. Local packets, results and summary: `var/phase2a-dev-20261111/` (private runtime, not committed).
- Standard-library `trace` over the full 298-test suite measured statement execution: retrieval `140/143` (**97.9%**), CLI `65/80` (**81.2%**). These are line-execution figures for those two modules, not branch or whole-project coverage.

| Case | Trusted outcome | Stop reason | Reported tokens | Active ms |
| --- | --- | --- | --- | --- |
| DEV-001 | NEEDS_INFORMATION | MODEL_INVALID_OUTPUT | 8299 | 32066 |
| DEV-002 | NEEDS_INFORMATION | MODEL_INVALID_OUTPUT | 8285 | 27856 |
| DEV-003 | NEEDS_INFORMATION | MODEL_INVALID_OUTPUT | 8296 | 30084 |
| DEV-004 | NEEDS_INFORMATION | CHECKS_COMPLETED | 7598 | 23237 |
| DEV-005 | NEEDS_INFORMATION | MODEL_INVALID_OUTPUT | 8189 | 28127 |
| DEV-006 | NEEDS_INFORMATION | CHECKS_COMPLETED | 7175 | 21756 |
| DEV-007 | NEEDS_INFORMATION | CHECKS_COMPLETED | 8029 | 25591 |
| DEV-008 | NEEDS_INFORMATION | CHECKS_COMPLETED | 6680 | 19976 |
| DEV-009 | FLAGGED_FOR_INVESTIGATION | CHECKS_COMPLETED | 7211 | 23786 |
| DEV-010 | NEEDS_INFORMATION | MODEL_INVALID_OUTPUT | 8267 | 28860 |
| DEV-011 | NEEDS_INFORMATION | CHECKS_COMPLETED | 7594 | 30286 |
| DEV-012 | FLAGGED_FOR_INVESTIGATION | CHECKS_COMPLETED | 7177 | 26177 |

## Pick-up notes
Continue with Phase 2B (persistent run-bound evidence ledger), then 2C–2E required checks/citation support and 2F–2J bounded execution. Retrieval alone does not establish semantic support. Current baseline still has Phase 1 outcome validation (M1 only, no trusted C2–C6 completion); its smoke outcomes are not full SRS-compliant triage. No PII scanner exists yet; model inputs must remain synthetic.

## Reproduce the development smoke pass

Requires the course key in local `.env`; makes 12 live calls using only the development set. Results and packets stay in gitignored `var/`. This is a smoke pass, not the frozen three-mode evaluation. From the repository root:

```bash
uv run python - <<'PY'
"""One Phase 2A development smoke pass; never reads the frozen evaluation sets."""
import io
import json
from pathlib import Path

from adjudicator.cli import _live_client
from adjudicator.contracts.schemas import ClaimInput, InvoicePayload, PDFConfirmationRequest
from adjudicator.ingestion.intake import confirm_invoice, investigation_inputs, load_draft, submit_claim
from adjudicator.ingestion.pdf import store_upload
from adjudicator.retrieval.policy import INITIAL_QUERIES, load_policy
from adjudicator.settings import Settings
from adjudicator.storage.db import connect
from adjudicator.workflows.baseline import build_packet, run_baseline

root = Path.cwd()
out = root / "var/phase2a-dev-20261111"
out.mkdir(parents=True, exist_ok=True)
settings = Settings()
index = load_policy(settings.policy_manifest_path)
client = _live_client(settings)
dataset = json.loads((root / "data/cases/dev_cases.json").read_text())
assert dataset["split"] == "development" and len(dataset["cases"]) == 12
summary = []
for case in dataset["cases"]:
    # Only the synthetic claim and human-confirmed invoice enter the packet; labels stay out.
    assert case["claim"]["narrative"].startswith("SYNTHETIC:")
    with connect(":memory:") as conn:
        data = dict(case["claim"])
        if data["input_mode"] == "PDF_UPLOAD":
            artifact = store_upload(conn, out / "uploads", case["case_id"],
                                    io.BytesIO((root / case["invoice_pdf"]).read_bytes()), settings.upload_max_bytes)
            data["artifact_id"] = artifact.artifact_id
        claim = ClaimInput.model_validate(data)
        state = submit_claim(conn, out / "uploads", claim)
        if data["input_mode"] == "PDF_UPLOAD":
            draft = load_draft(conn, state.case_id, state.draft_version)
            assert not draft.gaps and InvoicePayload.model_validate(draft.invoice) == InvoicePayload.model_validate(case["expected_confirmed_invoice"])
            confirm_invoice(conn, PDFConfirmationRequest(
                action_id="phase2a-dev-confirm", case_id=state.case_id, artifact_id=state.artifact_id,
                draft_version=state.draft_version, expected_case_version=state.version,
                confirmed_invoice=InvoicePayload.model_validate(draft.invoice)))
        claim, invoice, version = investigation_inputs(conn, state.case_id)
        chunks = index.initial_chunks(claim.policy_id, claim.policy_version)
        provenance = {**index.provenance, "queries": list(INITIAL_QUERIES), "chunk_ids": [c.chunk_id for c in chunks]}
        packet = build_packet(claim, chunks, invoice, policy_provenance=provenance)
        result = run_baseline(packet, client, case_id=claim.case_id, run_id=f"p2a-{claim.case_id}",
                              max_active_seconds=settings.max_active_seconds, max_tokens=settings.max_tokens)
        (out / f"{claim.case_id}-packet.json").write_text(packet.model_dump_json(indent=2))
        (out / f"{claim.case_id}-result.json").write_text(result.model_dump_json(indent=2))
        row = dict(case_id=claim.case_id, expected=case["expected_outcome"], actual=result.triage_outcome.value,
                   model=result.model_id, tokens=result.counters.tokens_used, active_ms=result.counters.active_ms,
                   stop=result.stop_reason.value, validation_errors=result.validation_errors)
        summary.append(row)
        (out / "summary.json").write_text(json.dumps(summary, indent=2))
        print(json.dumps(row), flush=True)
PY
```

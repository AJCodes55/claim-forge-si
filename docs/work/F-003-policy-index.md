# F-003: Phase 2A policy extraction and index

Status: SCOPED (next) · Owner: unassigned · Rollback point: `08c23f5` · Plan reference: PLAN.md 2A, 2C (retrieval set); SRS FR03

## Scope
Replace the 2 synthetic policy chunks with chunks extracted from `data/policies/ho3_sample_policy_v1.pdf`, plus a simple local retriever. Out of scope: embeddings, reranking (only if measured retrieval misses justify them), citation verification (2D), evidence ledger (2B).

## Steps
1. [ ] Extract 22 pages with page index; flag pages with too little text instead of indexing them. Confirm the owner-password flag does not block extraction.
2. [ ] Chunk by policy section heading; keep exclusions/deductible with enough adjacent context. Chunk IDs stable across runs.
3. [ ] Simple keyword retriever (no new dependency without asking).
4. [ ] Retrieval test set (~8 queries) using `configs/policy_manifest.json` key pages: coverage p8, wear and tear p9, Windstorm Or Hail p10, Neglect/workmanship p12, policy period p15, deductible p3, plus one irrelevant and one missing-passage query.
5. [ ] Wire baseline to real chunks; run once on the 12 dev cases (live model, ~40K tokens) and record results here.

## Tried
(none yet)

## Verification
(to fill: retrieval test results, full suite count, dev baseline outcomes)

## Pick-up notes
Start at step 1. Update `docs/FLOW.md` section 1 step 3 when the CLI stops reading `--chunks` from a fixture.

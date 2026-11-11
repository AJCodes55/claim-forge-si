# F-004: Phase 1 closeout — source permissions, model caps, tax semantics

Status: DONE · Owner: AI session · Started: 2026-11-11 · Rollback point: `ffd92ab` · Plan reference: PLAN 1B, PLAN arithmetic gate (line 230)

## Scope
Close three Phase 1 gaps called out before starting Phase 2: (1) Open-Meteo permitted use, (2) course-model structured-output / quota record, (3) missing tax-rate semantics must be UNRESOLVED even when amounts balance.

## Steps
1. [x] Read Open-Meteo terms; record educational-use + CC BY 4.0 + free rate limits in `docs/source_validation.md`.
2. [x] Live-probe Portkey gpt-5-nano with `response_format: json_object` and `json_schema` strict; record results. Quota numbers remain UNKNOWN (no course publication; 429 handling already unit-tested).
3. [x] Fix `tools/arithmetic.py`: stated tax without tax rate → unresolved item + still reconcile total. Update `test_stated_tax_without_rate_*`.

## Tried
- Model probe first failed in sandbox (`httpx.ProxyError: 403`); reran with unrestricted permissions → both formats HTTP 200.

## Verification
- Reproduced bug then fix: invoice with `stated_tax_amount` and no `tax_rate` → `UNRESOLVED` with message `tax rate not declared; stated tax used for reconciliation only`; total check within tolerance.
- `uv run pytest -q` → 274 passed.
- Structured output: both `json_object` and strict `json_schema` returned `{"ok": true}` from served model `gpt-5-nano-2025-08-07`.

## Pick-up notes
Phase 1 source/arithmetic gate closed. Next: `docs/work/F-003-policy-index.md` (Phase 2A). Attribute Open-Meteo in any report/demo that shows weather evidence.

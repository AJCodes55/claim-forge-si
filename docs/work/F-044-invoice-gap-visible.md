# F-044: Show unexplained invoice gaps on the result card
Status: DONE (local commit, not pushed)
Owner: AJ with Kiro · Started: 2026-12-03 · Rollback point: 1540e62
Plan reference: FR04 invoice arithmetic, Phase 4 UI
## Scope
AJ: an adjuster cannot see why DEV-005 needs information; the $1,144.28 gap
appeared nowhere. Two changes, applied to every case the same way:
1. `tools/arithmetic.py`: when the total cannot be reconciled (no tax rule, or
   discount timing unknown), the unresolved message now names the stated total,
   the gap, its direction and the (discounted) subtotal. Computed in Decimal.
2. `ui/progress-view.mjs`: the RECOMMENDATION card lists every
   `arithmetic.unresolved` item ("Invoice: ...") under the existing mismatch lines.
Outcome rules, statuses and the ArithmeticResult schema are unchanged.
Out of scope: making DEV-005's invoice follow-up option available (it requires a
saved MISMATCH by design).
## Verification
- `tests/test_arithmetic.py`: 18 passed, incl. above/below and discounted-base wording.
- Full suite `env -u MAX_TOKENS uv run pytest -q`: 1322 passed, 2 existing skips.
- `node --test tests/ui/*.test.mjs`: 82 passed. Release gate: PASS, nine checks.
- Offline browser runs (fake model, fresh DB): DEV-005 card shows "stated total
  $15,014.28 is $1,144.28 above the subtotal $13,870.00"; DEV-008 shows
  "line L2: unit missing"; DEV-009 still shows its $45.00 line mismatch.
## Pick-up notes
Runs saved before this change keep the old message text; rerun to see the amounts.
The message text is part of the evidence packet, so new runs are not byte-identical
to build 13347ac. Frozen results are unaffected.

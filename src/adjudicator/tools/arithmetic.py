"""FR04 deterministic invoice arithmetic, outside the model.

Rounding: each computed amount is rounded to cents with ROUND_HALF_UP.
Tolerance: |stated - expected| <= $0.01 passes. Each step is checked against the
*stated* value of the previous step so one bad line is reported once, not cascaded.
Materiality (what makes a mismatch a FLAG) is a labeling-guideline decision, not this tolerance.
"""

from decimal import ROUND_HALF_UP, Decimal

from adjudicator.contracts.schemas import ArithmeticCheck, ArithmeticResult, InvoicePayload

CENT = Decimal("0.01")
TOLERANCE = Decimal("0.01")
ROUNDING = "ROUND_HALF_UP to 0.01 USD per computed amount"
LIMITATION = "Arithmetic consistency only; does not establish fair-market pricing or tax-rate compliance."


def usd(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def check_invoice(inv: InvoicePayload) -> ArithmeticResult:
    checks: list[ArithmeticCheck] = []
    unresolved: list[str] = []
    limitations = [LIMITATION]

    def compare(check_id: str, expected: Decimal, stated: Decimal) -> None:
        expected = usd(expected)
        diff = stated - expected
        checks.append(ArithmeticCheck(check_id=check_id, expected=expected, stated=stated, difference=diff, within_tolerance=abs(diff) <= TOLERANCE))

    for item in inv.line_items:
        if item.unit is None:
            unresolved.append(f"line {item.line_id}: unit missing")
        compare(f"line:{item.line_id}", item.quantity * item.unit_price, item.stated_amount)

    lines_sum = sum((i.stated_amount for i in inv.line_items), Decimal("0"))
    if inv.stated_subtotal is not None:
        compare("subtotal", lines_sum, inv.stated_subtotal)
    subtotal = inv.stated_subtotal if inv.stated_subtotal is not None else lines_sum

    discount = inv.discount_amount or Decimal("0")
    tax: Decimal | None
    if discount and inv.discount_timing is None and inv.tax_rate not in (None, Decimal("0")):
        unresolved.append("discount timing (before/after tax) not declared; taxable base unknown")
        tax = None
    elif inv.tax_rate is not None:
        base = subtotal - discount if inv.discount_timing == "BEFORE_TAX" else subtotal
        expected_tax = usd(base * inv.tax_rate)
        if inv.stated_tax_amount is not None:
            compare("tax", expected_tax, inv.stated_tax_amount)
        tax = inv.stated_tax_amount if inv.stated_tax_amount is not None else expected_tax
    elif inv.stated_tax_amount is not None:
        # PLAN arithmetic gate: stated tax can reconcile the total, but missing tax-rate
        # semantics still leave the tax check unresolved even when amounts balance.
        # Called from build_packet via check_invoice; feeds decide_outcome.
        unresolved.append("tax rate not declared; stated tax used for reconciliation only")
        limitations.append("No tax rate declared; stated tax used for reconciliation only.")
        tax = inv.stated_tax_amount
    else:
        unresolved.append("tax rule not declared")
        tax = None

    if tax is not None:
        compare("total", subtotal - discount + tax, inv.stated_total)
    elif abs(inv.stated_total - usd(subtotal - discount)) > TOLERANCE:
        # Name the unexplained amount so the adjuster can ask about it; the UI shows this text verbatim.
        base = usd(subtotal - discount)
        gap = inv.stated_total - base
        unresolved.append(f"grand total cannot be reconciled without the tax rule: stated total ${inv.stated_total:,} is "
                          f"${abs(gap):,} {'above' if gap > 0 else 'below'} the {'discounted ' if discount else ''}subtotal ${base:,}")

    mismatches = [c.check_id for c in checks if not c.within_tolerance]
    status = "MISMATCH" if mismatches else "UNRESOLVED" if unresolved else "CONSISTENT"
    return ArithmeticResult(
        status=status, checks=checks, mismatches=mismatches, unresolved=unresolved,
        rounding=ROUNDING, tolerance_usd=TOLERANCE, limitations=limitations,
    )

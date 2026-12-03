from decimal import Decimal as D

import pytest
from pydantic import ValidationError

from adjudicator.contracts.schemas import InvoicePayload
from adjudicator.tools.arithmetic import check_invoice


def inv(lines, **kw):
    items = [
        {"line_id": f"L{i}", "description": "item", "quantity": q, "unit": "each", "unit_price": p, "stated_amount": s}
        for i, (q, p, s) in enumerate(lines, 1)
    ]
    return InvoicePayload(line_items=items, **kw)


def test_exact_totals_with_tax():
    r = check_invoice(inv([("24", "385.00", "9240.00"), ("6", "92.50", "555.00")],
                          stated_subtotal="9795.00", tax_rate="0.0825", stated_tax_amount="808.09", stated_total="10603.09"))
    assert r.status == "CONSISTENT" and r.mismatches == [] and r.unresolved == []


def test_rounding_half_up_boundary():
    # 3 * 0.335 = 1.005 -> 1.01 (HALF_UP). Stated 1.00 is a $0.01 difference: within tolerance.
    assert check_invoice(inv([("3", "0.335", "1.00")], tax_rate="0", stated_total="1.00")).status == "CONSISTENT"
    r = check_invoice(inv([("3", "0.335", "0.99")], tax_rate="0", stated_total="0.99"))
    assert r.mismatches == ["line:L1"]
    assert r.checks[0].expected == D("1.01") and r.checks[0].difference == D("-0.02")


def test_mismatched_line_reported_once():
    r = check_invoice(inv([("24", "385.00", "9420.00"), ("6", "92.50", "555.00")],
                          stated_subtotal="9975.00", tax_rate="0", stated_total="9975.00"))
    assert r.status == "MISMATCH" and r.mismatches == ["line:L1"]


def test_mismatched_grand_total():
    r = check_invoice(inv([("2", "50.00", "100.00")], tax_rate="0.10", stated_tax_amount="10.00", stated_total="120.00"))
    assert r.mismatches == ["total"]


def test_discount_before_tax():
    # base = 1000 - 100 = 900; tax 8% = 72.00; total = 1000 - 100 + 72 = 972.00
    r = check_invoice(inv([("1", "1000.00", "1000.00")], tax_rate="0.08", stated_tax_amount="72.00",
                          discount_amount="100.00", discount_timing="BEFORE_TAX", stated_total="972.00"))
    assert r.status == "CONSISTENT"


def test_discount_after_tax():
    # tax on full 1000 = 80.00; total = 1000 - 100 + 80 = 980.00
    r = check_invoice(inv([("1", "1000.00", "1000.00")], tax_rate="0.08", stated_tax_amount="80.00",
                          discount_amount="100.00", discount_timing="AFTER_TAX", stated_total="980.00"))
    assert r.status == "CONSISTENT"


def test_discount_without_timing_is_unresolved():
    r = check_invoice(inv([("1", "1000.00", "1000.00")], tax_rate="0.08", discount_amount="100.00", stated_total="972.00"))
    assert r.status == "UNRESOLVED" and "discount timing" in r.unresolved[0]


def test_missing_tax_rule_unresolved_even_if_balanced():
    r = check_invoice(inv([("1", "500.00", "500.00")], stated_total="500.00"))
    assert r.status == "UNRESOLVED" and r.unresolved == ["tax rule not declared"]


def test_missing_tax_rule_with_gap():
    r = check_invoice(inv([("40", "12.50", "500.00")], stated_total="541.25"))
    assert r.status == "UNRESOLVED" and len(r.unresolved) == 2 and r.mismatches == []
    assert r.unresolved[1].endswith("stated total $541.25 is $41.25 above the subtotal $500.00")
def test_unexplained_total_names_discounted_base_and_direction():
    r = check_invoice(inv([("1", "1000.00", "1000.00")], tax_rate="0.08", discount_amount="100.00", stated_total="850.00"))
    assert r.unresolved[-1].endswith("stated total $850.00 is $50.00 below the discounted subtotal $900.00")


def test_stated_tax_without_rate_is_unresolved_even_if_balanced():
    # PLAN: stated tax reconciles the total but missing tax-rate semantics stay unresolved.
    r = check_invoice(inv([("1", "500.00", "500.00")], stated_tax_amount="41.25", stated_total="541.25"))
    assert r.status == "UNRESOLVED"
    assert r.mismatches == []
    assert any(c.check_id == "total" and c.within_tolerance for c in r.checks)
    assert r.unresolved == ["tax rate not declared; stated tax used for reconciliation only"]
    assert any("reconciliation only" in x for x in r.limitations)


def test_missing_unit_is_unresolved():
    i = InvoicePayload(line_items=[{"line_id": "L1", "description": "x", "quantity": "1", "unit_price": "5.00", "stated_amount": "5.00"}],
                       tax_rate="0", stated_total="5.00")
    assert check_invoice(i).unresolved == ["line L1: unit missing"]


@pytest.mark.parametrize("field,value", [("unit_price", "NaN"), ("unit_price", "Infinity"), ("quantity", "0"),
                                         ("stated_amount", "-1.00"), ("stated_amount", "1.001"), ("unit_price", "1e20")])
def test_invalid_numbers_rejected(field, value):
    line = {"line_id": "L1", "description": "x", "quantity": "1", "unit": "each", "unit_price": "1.00", "stated_amount": "1.00"}
    line[field] = value
    with pytest.raises(ValidationError):
        InvoicePayload(line_items=[line], stated_total="1.00")

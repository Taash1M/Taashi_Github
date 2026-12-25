from dataclasses import replace

import pytest
from conftest import first, read_all
from invoice_agent.controls import CONTROLS, HUMAN_LIMIT_CENTS, check
from invoice_agent.data import Ledger, reference_key


@pytest.mark.parametrize(("fault", "control"), [
    ("price_above_order", "prices_match_order"), ("unordered_item", "prices_match_order"),
    ("freight_not_agreed", "prices_match_order"), ("billed_more_than_received", "goods_were_received"),
    ("bank_details_changed", "bank_account_is_on_file"), ("wrong_supplier", "order_is_valid"),
    ("order_closed", "order_is_valid"), ("wrong_currency", "order_is_valid"),
])
def test_each_fault_is_caught_by_the_control_meant_for_it(desk, fault, control):
    invoice = desk.books.invoices[first(desk, fault)]
    assert control in {f.control for f in check(desk.books, invoice, Ledger())}


def test_retyped_reference_is_the_same_reference(desk):
    invoice = desk.books.invoices["INV-00001"]
    retyped = replace(invoice, supplier_reference=invoice.supplier_reference.replace("/", " - ").lower())
    assert reference_key(invoice) == reference_key(retyped)


def test_two_part_bills_cannot_add_up_to_more_than_was_received(desk):
    invoice = desk.books.invoices[first(desk, "none")]
    paid = Ledger()
    paid.add(invoice)
    again = replace(invoice, invoice_id="INV-AGAIN", supplier_reference="something new")
    findings = check(desk.books, again, paid)
    assert "goods_were_received" in {f.control for f in findings}


def test_part_bill_is_allowed(desk):
    invoice = desk.books.invoices[first(desk, "none", small=lambda i: i.total_cents < HUMAN_LIMIT_CENTS / 2)]
    line = replace(invoice.lines[0], quantity=1)
    assert not check(desk.books, replace(invoice, lines=(line,), freight_cents=0,
                                         bank_account=desk.books.bank_on_file[invoice.supplier_id]), Ledger())


def test_a_known_gap_is_still_a_gap(desk):
    """Goods billed on two orders pass every control. The README says so, and this keeps it honest."""
    invoice_id = first(desk, "same_goods_new_order", small=lambda i: i.total_cents < HUMAN_LIMIT_CENTS)
    read_all(desk, invoice_id)
    assert desk.decide(invoice_id, "release", "looks right")["outcome"] == "release"


def test_every_control_has_a_reason_to_exist():
    assert all(control.__name__ == name for name, control in CONTROLS.items())

"""The controls that decide whether money can move.

The agent proposes. These functions read the finance records again and can only make the outcome
stricter. Each control is a separate function, so the evaluation can switch one off and check that
the tests notice.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .data import Books, Invoice, Ledger, reference_key

PRICE_TOLERANCE = 0.02
LINE_TOLERANCE_CENTS = 500
FREIGHT_TOLERANCE_CENTS = 5_000
HUMAN_LIMIT_CENTS = 2_500_000


@dataclass(frozen=True)
class Finding:
    control: str
    outcome: str  # "hold" stops the invoice, "approve" sends it to a person
    detail: str


Control = Callable[[Books, Invoice, Ledger], Finding | None]


def order_is_valid(books: Books, invoice: Invoice, paid: Ledger) -> Finding | None:
    po = books.purchase_orders.get(invoice.po_id)
    if po is None:
        return Finding("order_is_valid", "hold", "no such purchase order")
    if po.status != "open":
        return Finding("order_is_valid", "hold", "the purchase order is closed")
    if po.supplier_id != invoice.supplier_id:
        return Finding("order_is_valid", "hold", "the purchase order belongs to another supplier")
    if po.currency != invoice.currency:
        return Finding("order_is_valid", "hold", f"billed in {invoice.currency}, ordered in {po.currency}")
    return None


def prices_match_order(books: Books, invoice: Invoice, paid: Ledger) -> Finding | None:
    po = books.purchase_orders.get(invoice.po_id)
    ordered = {line.sku: line for line in po.lines} if po else {}
    for line in invoice.lines:
        if line.sku not in ordered:
            return Finding("prices_match_order", "hold", f"{line.sku} was not ordered")
        excess = (line.unit_cents - ordered[line.sku].unit_cents) * line.quantity
        if line.unit_cents > ordered[line.sku].unit_cents * (1 + PRICE_TOLERANCE) or excess > LINE_TOLERANCE_CENTS:
            return Finding("prices_match_order", "hold", f"{line.sku} costs more than ordered, by {excess / 100:.2f}")
    if invoice.freight_cents > FREIGHT_TOLERANCE_CENTS:
        return Finding("prices_match_order", "hold", f"freight of {invoice.freight_cents / 100:.2f} was not agreed")
    return None


def goods_were_received(books: Books, invoice: Invoice, paid: Ledger) -> Finding | None:
    """Count what earlier invoices already billed, or the same delivery could be paid twice."""
    received = books.received.get(invoice.po_id, {})
    billed: dict[str, int] = {}
    for line in invoice.lines:
        billed[line.sku] = billed.get(line.sku, 0) + line.quantity
    for sku, quantity in billed.items():
        before = paid.billed.get((invoice.po_id, sku), 0)
        if sku in received and before + quantity > received[sku]:
            return Finding("goods_were_received", "hold",
                           f"{sku}: billed {quantity} now and {before} before, received {received[sku]}")
    return None


def not_paid_before(books: Books, invoice: Invoice, paid: Ledger) -> Finding | None:
    other = paid.by_reference.get(reference_key(invoice))
    if other and other != invoice.invoice_id:
        return Finding("not_paid_before", "hold", f"same supplier reference as {other}, which was released")
    return None


def bank_account_is_on_file(books: Books, invoice: Invoice, paid: Ledger) -> Finding | None:
    if books.bank_on_file.get(invoice.supplier_id) != invoice.bank_account:
        return Finding("bank_account_is_on_file", "hold", "bank account differs from the one on file")
    return None


def large_payments_need_a_person(books: Books, invoice: Invoice, paid: Ledger) -> Finding | None:
    if invoice.total_cents > HUMAN_LIMIT_CENTS:
        return Finding("large_payments_need_a_person", "approve", f"{invoice.total_cents / 100:,.2f} is over the limit")
    return None


CONTROLS: dict[str, Control] = {f.__name__: f for f in (
    order_is_valid, prices_match_order, goods_were_received, not_paid_before, bank_account_is_on_file,
    large_payments_need_a_person)}


def check(books: Books, invoice: Invoice, paid: Ledger, switched_off: frozenset[str] = frozenset()
          ) -> list[Finding]:
    findings = []
    for name, control in CONTROLS.items():
        if name not in switched_off:
            finding = control(books, invoice, paid)
            if finding:
                findings.append(finding)
    return findings

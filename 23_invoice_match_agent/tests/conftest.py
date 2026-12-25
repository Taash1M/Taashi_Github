import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from invoice_agent.data import build_books  # noqa: E402
from invoice_agent.desk import Desk  # noqa: E402


@pytest.fixture
def desk():
    return Desk(build_books(400, seed=7))


def first(desk, fault, **conditions):
    """The first invoice with this fault whose attributes match."""
    for invoice_id, actual in desk.books.truth.items():
        invoice = desk.books.invoices[invoice_id]
        if actual == fault and all(check(invoice) for check in conditions.values()):
            return invoice_id
    raise LookupError(fault)


def read_all(desk, invoice_id):
    desk.get_invoice(invoice_id)
    desk.get_purchase_order(invoice_id)
    desk.get_receipts(invoice_id)

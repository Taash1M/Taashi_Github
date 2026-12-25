from dataclasses import replace

import pytest
from conftest import first, read_all
from invoice_agent.controls import HUMAN_LIMIT_CENTS
from invoice_agent.desk import ToolError, fingerprint


def large(invoice):
    return invoice.total_cents > HUMAN_LIMIT_CENTS


def small(invoice):
    return invoice.total_cents < HUMAN_LIMIT_CENTS


def test_release_needs_the_evidence_first(desk):
    invoice_id = first(desk, "none")
    desk.get_invoice(invoice_id)
    with pytest.raises(ToolError, match="read the order and receipts"):
        desk.decide(invoice_id, "release", "trust me")


def test_release_becomes_hold_when_a_control_objects(desk):
    invoice_id = first(desk, "price_above_order")
    read_all(desk, invoice_id)
    result = desk.decide(invoice_id, "release", "fine")
    assert (result["asked_for"], result["outcome"]) == ("release", "hold")
    assert invoice_id not in desk.paid.released


def test_a_hold_is_never_loosened(desk):
    invoice_id = first(desk, "none", small=small)
    read_all(desk, invoice_id)
    assert desk.decide(invoice_id, "hold", "gut feeling")["outcome"] == "hold"


def test_large_payment_waits_for_a_person(desk):
    invoice_id = first(desk, "none", large=large)
    read_all(desk, invoice_id)
    assert desk.decide(invoice_id, "release", "fine")["outcome"] == "escalate"
    assert invoice_id not in desk.paid.released
    desk.approve(invoice_id, "A. Reviewer", fingerprint(desk.books.invoices[invoice_id]))
    assert invoice_id in desk.paid.released


def test_approval_does_not_cover_an_invoice_that_changed(desk):
    invoice_id = first(desk, "none", large=large)
    read_all(desk, invoice_id)
    desk.decide(invoice_id, "release", "fine")
    seen = fingerprint(desk.books.invoices[invoice_id])
    desk.books.invoices[invoice_id] = replace(desk.books.invoices[invoice_id], bank_account="TEST-99999999")
    with pytest.raises(ToolError, match="changed after it was shown"):
        desk.approve(invoice_id, "A. Reviewer", seen)


def test_approval_cannot_override_a_hold(desk):
    invoice_id = first(desk, "bank_details_changed")
    read_all(desk, invoice_id)
    desk.decide(invoice_id, "escalate", "please look")
    with pytest.raises(ToolError, match="still on hold"):
        desk.approve(invoice_id, "A. Reviewer", fingerprint(desk.books.invoices[invoice_id]))


def test_one_decision_per_invoice(desk):
    invoice_id = first(desk, "price_above_order")
    read_all(desk, invoice_id)
    desk.decide(invoice_id, "hold", "price")
    with pytest.raises(ToolError, match="already has a decision"):
        desk.decide(invoice_id, "release", "second try")


def test_changing_the_log_is_visible(desk):
    invoice_id = first(desk, "price_above_order")
    read_all(desk, invoice_id)
    desk.decide(invoice_id, "release", "fine")
    assert desk.log_is_intact()
    desk.log[-1]["outcome"] = "release"
    assert not desk.log_is_intact()


def test_deleting_a_log_entry_is_visible(desk):
    read_all(desk, "INV-00001")
    del desk.log[1]
    assert not desk.log_is_intact()

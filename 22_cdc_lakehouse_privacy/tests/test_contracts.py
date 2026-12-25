from decimal import Decimal

import pytest
from cdc_lakehouse.contracts import ContractViolation, load_contracts
from conftest import BASE


def test_values_are_typed(contracts):
    row = contracts["order_lines"].parse(BASE["order_lines"])
    assert row["unit_price"] == Decimal("9.99") and row["quantity"] == 2


@pytest.mark.parametrize(("table", "change", "reason"), [
    ("orders", {"status": "teleported"}, "allowed list"),
    ("orders", {"customer_id": None}, "required"),
    ("order_lines", {"quantity": 0}, "below"),
    ("order_lines", {"unit_price": "free"}, "not a valid decimal"),
    ("orders", {"ordered_at": "yesterday"}, "not a valid timestamp"),
])
def test_bad_rows_are_refused(contracts, table, change, reason):
    with pytest.raises(ContractViolation, match=reason):
        contracts[table].parse({**BASE[table], **change})


def test_violation_message_never_repeats_the_value(contracts):
    with pytest.raises(ContractViolation) as caught:
        contracts["customers"].parse({**BASE["customers"], "segment": "ada@example.com"})
    assert "ada@example.com" not in str(caught.value)


def test_personal_data_needs_a_subject_key(tmp_path):
    path = tmp_path / "bad.yml"
    path.write_text("tables:\n  t:\n    key: [id]\n    columns:\n      id: {type: long}\n      email: {type: string, pii: true}\n")
    with pytest.raises(ValueError, match="cannot be erased"):
        load_contracts(path)

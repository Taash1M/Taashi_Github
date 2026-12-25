from pathlib import Path

import pandas as pd
import pytest
from validate_orders import check, load_suite, main

DATA = Path(__file__).resolve().parents[1] / "data"
GOOD = {"order_id": 1, "customer_id": 9, "order_total": 10.0, "currency": "USD", "ordered_at": "2026-06-01T09:12:00Z"}


@pytest.mark.parametrize(("change", "reason"), [
    ({"order_id": None}, "order_id: not_be_null"),
    ({"customer_id": None}, "customer_id: not_be_null"),
    ({"order_total": None}, "order_total: not_be_null"),
    ({"order_total": -0.01}, "order_total: be_between"),
    ({"currency": "usd"}, "currency: match_regex"),
    ({"ordered_at": "01/06/2026 12:45"}, "ordered_at: match_regex"),
])
def test_each_rule_catches_its_own_mistake(change, reason):
    orders = pd.DataFrame([GOOD, {**GOOD, "order_id": 2, **change}])
    assert check(orders, load_suite()) == {1: [reason]}


def test_both_copies_of_a_repeated_order_are_set_aside():
    assert check(pd.DataFrame([GOOD, GOOD]), load_suite()) == {0: ["order_id: be_unique"], 1: ["order_id: be_unique"]}


def test_a_clean_file_may_be_loaded(tmp_path):
    assert main([str(DATA / "orders_clean.csv"), "--output", str(tmp_path)]) == 0
    assert len(pd.read_csv(tmp_path / "orders_good.csv")) == 3


def test_a_bad_file_is_blocked_and_the_rows_are_kept(tmp_path):
    assert main([str(DATA / "orders_sample.csv"), "--output", str(tmp_path)]) == 1
    assert len(pd.read_csv(tmp_path / "orders_good.csv")) == 3
    aside = pd.read_csv(tmp_path / "orders_set_aside.csv")
    assert list(aside["order_id"]) == [3, 4, 5, 6, 6, 7]


def test_a_missing_column_stops_the_run():
    orders = pd.DataFrame([{k: v for k, v in GOOD.items() if k != "currency"}])
    with pytest.raises(ValueError, match="currency"):
        check(orders, load_suite())


def test_an_empty_file_stops_the_run():
    with pytest.raises(ValueError, match="no rows"):
        check(pd.DataFrame(columns=list(GOOD)), load_suite())

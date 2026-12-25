import pytest
from cdc_lakehouse.events import decode
from cdc_lakehouse.sink import IcebergSink
from conftest import event, rows


def test_latest_change_wins(lake):
    catalog, sink, _ = lake
    sink.write([event("orders", 0), event("orders", 1, "u", status="shipped")])
    sink.write([event("orders", 2, "u", status="delivered")])
    assert [r["status"] for r in rows(catalog, "current.orders")] == ["delivered"]
    assert len(rows(catalog, "log.orders")) == 3


def test_replaying_a_batch_changes_nothing(lake):
    catalog, sink, _ = lake
    batch = [event("orders", i, order_id=i) for i in range(5)]
    sink.write(batch)
    sink.write(batch)
    assert len(rows(catalog, "current.orders")) == 5
    assert len(rows(catalog, "log.orders")) == 5


def test_crash_between_commits_loses_and_repeats_nothing(lake, contracts):
    catalog, sink, _ = lake
    sink.write([event("orders", 0, order_id=1)])
    batch = [event("orders", 1, "u", order_id=1, status="shipped"), event("orders", 2, order_id=2)]
    with pytest.raises(RuntimeError, match="simulated crash"):
        sink.write(batch, crash_after_log=True)
    assert sink.next_offsets("orders") == {0: 1}, "the restart must go back to the table that is behind"

    IcebergSink(catalog, contracts).write(batch)
    assert {r["order_id"]: r["status"] for r in rows(catalog, "current.orders")} == {1: "shipped", 2: "placed"}
    assert sorted(r["_offset"] for r in rows(catalog, "log.orders")) == [0, 1, 2]


def test_offsets_are_tracked_per_partition(lake):
    catalog, sink, _ = lake
    sink.write([event("orders", 7, partition=0, order_id=1), event("orders", 3, partition=1, order_id=2)])
    assert sink.next_offsets("orders") == {0: 8, 1: 4}


def test_delete_removes_the_row_but_keeps_the_log(lake):
    catalog, sink, _ = lake
    sink.write([event("order_lines", 0), event("order_lines", 1, line_no=2)])
    sink.write([event("order_lines", 2, "d", line_no=2)])
    assert [r["line_no"] for r in rows(catalog, "current.order_lines")] == [1]
    assert sorted(r["_op"] for r in rows(catalog, "log.order_lines")) == ["delete", "insert", "insert"]


def test_insert_and_delete_in_one_batch_leaves_no_row(lake):
    catalog, sink, _ = lake
    sink.write([event("orders", 0), event("orders", 1, "d")])
    assert rows(catalog, "current.orders") == []


def test_composite_keys_only_touch_their_own_row(lake):
    catalog, sink, _ = lake
    sink.write([event("order_lines", i, order_id=o, line_no=n) for i, (o, n) in
                enumerate([(1, 1), (1, 2), (2, 1), (2, 2), (3, 1)])])
    sink.write([event("order_lines", 10, "u", order_id=1, line_no=2, quantity=9),
                event("order_lines", 11, "u", order_id=2, line_no=1, quantity=8)])
    assert {(r["order_id"], r["line_no"]): r["quantity"] for r in rows(catalog, "current.order_lines")} == {
        (1, 1): 2, (1, 2): 9, (2, 1): 8, (2, 2): 2, (3, 1): 2}


def test_bad_rows_go_to_quarantine_and_do_not_block_good_ones(lake):
    catalog, sink, _ = lake
    sink.write([event("orders", 0, order_id=1, status="teleported"), event("orders", 1, order_id=2)])
    assert [r["order_id"] for r in rows(catalog, "current.orders")] == [2]
    assert [(r["offset"], r["reason"]) for r in rows(catalog, "ops.quarantine")] == [
        (0, "status: value is not in the allowed list")]
    assert sink.next_offsets("orders") == {0: 2}


def test_log_has_no_personal_columns(lake):
    catalog, sink, _ = lake
    sink.write([event("customers", 0)])
    assert not {"email", "full_name", "phone"} & set(rows(catalog, "log.customers")[0])


def test_unknown_source_columns_are_not_stored(lake):
    catalog, sink, _ = lake
    sink.write([event("customers", 0, date_of_birth="1990-01-01")])
    assert "date_of_birth" not in rows(catalog, "current.customers")[0]


def test_tombstones_and_heartbeats_are_ignored():
    assert decode(0, 0, None) is None
    assert decode(0, 1, b'{"ts_ms": 1}') is None

from cdc_lakehouse.erase import drop_history, record_request, scrub_current, search
from cdc_lakehouse.sink import IcebergSink
from conftest import event, rows

VALUES = ["ada@example.com", "Ada Example", "+1-555-0100"]


def load_two_customers(sink):
    sink.write([event("customers", 0),
                event("customers", 1, customer_id=2, email="ben@example.com", full_name="Ben", phone="+1-555-0101")])


def test_a_plain_iceberg_delete_leaves_the_values_on_disk(lake, contracts):
    """This is the trap the project is about. If this ever fails, drop_history may not be needed."""
    catalog, sink, root = lake
    load_two_customers(sink)
    scrub_current(catalog, contracts["customers"], 1)
    assert rows(catalog, "current.customers") and search(root, VALUES), "old files should still hold the values"


def test_erasure_removes_every_trace_and_nobody_else(lake, contracts):
    catalog, sink, root = lake
    load_two_customers(sink)
    record_request(catalog, 1)
    scrub_current(catalog, contracts["customers"], 1)
    assert drop_history(catalog, "current.customers") > 0
    assert search(root, VALUES) == []
    kept = {r["customer_id"]: r["email"] for r in rows(catalog, "current.customers")}
    assert kept == {1: None, 2: "ben@example.com"}


def test_replay_does_not_bring_an_erased_person_back(lake, contracts):
    catalog, sink, root = lake
    load_two_customers(sink)
    record_request(catalog, 1)
    scrub_current(catalog, contracts["customers"], 1)
    drop_history(catalog, "current.customers")
    for name in ("log.customers", "current.customers"):
        catalog.drop_table(name)
    load_two_customers(IcebergSink(catalog, contracts))
    assert search(root, VALUES) == []
    assert {r["customer_id"] for r in rows(catalog, "current.customers")} == {1, 2}


def test_manifests_do_not_carry_personal_values_as_statistics(lake):
    catalog, sink, root = lake
    load_two_customers(sink)
    assert {f.kind for f in search(root, VALUES)} == {".parquet"}


def test_tables_still_work_after_history_is_dropped(lake, contracts):
    catalog, sink, _ = lake
    load_two_customers(sink)
    drop_history(catalog, "current.customers")
    sink.write([event("customers", 2, "u", customer_id=2, region="apac")])
    assert {r["customer_id"]: r["region"] for r in rows(catalog, "current.customers")} == {1: "emea", 2: "apac"}

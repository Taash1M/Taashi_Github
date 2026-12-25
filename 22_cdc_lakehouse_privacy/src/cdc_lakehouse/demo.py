"""Run the whole story against the local stack and write the numbers to results/run.json."""
from __future__ import annotations

import argparse
import json
import os
import platform
import random
import shutil
import time
import urllib.error
import urllib.request
from pathlib import Path

import psycopg
from confluent_kafka import Consumer, TopicPartition
from pyiceberg.catalog import load_catalog

from .contracts import load_contracts
from .erase import drop_history, record_request, scrub_current, search
from .reconcile import compare
from .settings import ROOT, Settings
from .sink import IcebergSink
from .stream import drain, partitions, purge_topic, read_events, read_topic
from .workload import churn, seed


def register_connector(settings: Settings) -> None:
    config = (ROOT / "connect" / "shop-connector.json").read_bytes()
    request = urllib.request.Request(f"{settings.connect_url}/connectors/shop/config", data=config, method="PUT",
                                     headers={"Content-Type": "application/json"})
    for _ in range(60):
        try:
            with urllib.request.urlopen(request, timeout=10):
                return
        except (urllib.error.URLError, ConnectionError):
            time.sleep(1)
    raise TimeoutError("Kafka Connect did not accept the connector")


def wait_for_quiet(settings: Settings, topics: list[str], *, minimum: int = 1, timeout: float = 90) -> int:
    """Wait until Debezium stops producing. Returns the number of records in the topics."""
    consumer = Consumer({"bootstrap.servers": settings.kafka, "group.id": "watermarks"})
    deadline, last, since = time.time() + timeout, -1, time.time()
    try:
        while time.time() < deadline:
            total = sum(consumer.get_watermark_offsets(TopicPartition(t, p), timeout=10)[1]
                        for t in topics for p in partitions(settings, t))
            if total != last:
                last, since = total, time.time()
            elif total >= minimum and time.time() - since > 3:
                return total
            time.sleep(0.5)
    finally:
        consumer.close()
    raise TimeoutError(f"topics did not settle, last count {last}")


def run(customers: int, orders: int, changes: int) -> dict:
    settings = Settings()
    rng = random.Random(20261225)
    shutil.rmtree(settings.warehouse, ignore_errors=True)
    (settings.warehouse / "data").mkdir(parents=True)
    contracts = load_contracts(ROOT / "contracts" / "shop.yml")
    catalog = load_catalog("shop", **settings.catalog_properties())
    topics = [settings.topic(t) for t in contracts]
    report: dict = {"input": {"customers": customers, "orders": orders, "changes": changes},
                    "machine": {"cpus": os.cpu_count(), "python": platform.python_version()}}

    seed(settings.pg_dsn, customers, orders, rng)
    register_connector(settings)
    snapshot_records = wait_for_quiet(settings, topics, minimum=customers + orders)

    sink = IcebergSink(catalog, contracts)
    started = time.perf_counter()
    consumed = drain(settings, sink)
    elapsed = time.perf_counter() - started
    report["snapshot"] = {"events": consumed, "seconds": round(elapsed, 2), "events_per_second": round(consumed / elapsed)}

    churn(settings.pg_dsn, changes, rng)
    wait_for_quiet(settings, topics, minimum=snapshot_records + 1)
    report["crash"] = crash_and_recover(settings, sink)
    started = time.perf_counter()
    consumed = drain(settings, sink)
    elapsed = time.perf_counter() - started
    report["changes"] = {"events": consumed, "seconds": round(elapsed, 2), "events_per_second": round(consumed / elapsed)}
    report["reconciliation"] = [compare(settings.pg_dsn, catalog, c) for c in contracts.values()]
    report["erasure"] = erase_one(settings, catalog, sink, contracts["customers"], subject_id=42, topics=topics)
    report["reconciliation_after_erasure"] = [compare(settings.pg_dsn, catalog, c) for c in contracts.values()]
    report["quarantined"] = len(catalog.load_table("ops.quarantine").scan().to_arrow())
    return report


def crash_and_recover(settings: Settings, sink: IcebergSink) -> dict:
    """Stop between the log commit and the current-state commit. The next drain has to put it right."""
    events = list(read_events(settings, sink, "orders"))
    try:
        sink.write(events, crash_after_log=True)
    except RuntimeError as exc:
        return {"events_in_flight": len(events), "failure": str(exc)}
    raise AssertionError("the simulated crash did not happen")


def erase_one(settings: Settings, catalog, sink: IcebergSink, contract, *, subject_id: int, topics: list[str]) -> dict:
    with psycopg.connect(settings.pg_dsn) as connection:
        values = [str(v) for v in connection.execute(
            "SELECT email, full_name, phone FROM shop.customers WHERE customer_id = %s", (subject_id,)).fetchone()]
    result: dict = {"files_with_values_before": len(search(settings.warehouse, values))}

    record_request(catalog, subject_id)
    with psycopg.connect(settings.pg_dsn) as connection:
        connection.execute("UPDATE shop.customers SET email = NULL, full_name = NULL, phone = NULL,"
                           " updated_at = clock_timestamp() WHERE customer_id = %s", (subject_id,))
    before = wait_for_quiet(settings, topics)
    drain(settings, sink)
    scrub_current(catalog, contract, subject_id)
    result["files_with_values_after_delete_only"] = len(search(settings.warehouse, values))
    result["unreferenced_files_removed"] = drop_history(catalog, f"current.{contract.name}")
    result["files_with_values_after_erasure"] = len(search(settings.warehouse, values))

    # Replay the topic from the start, while it still holds the old values, into a new warehouse state.
    replayed = replay_customers(settings, catalog, contract)
    result["events_replayed"] = replayed
    result["files_with_values_after_replay"] = len(search(settings.warehouse, values))

    result["records_in_topics_before_purge"] = before
    purge_topic(settings, sink, contract.name)
    result["stream_records_with_values_after_purge"] = count_in_stream(settings, contract.name, values)
    return result


def replay_customers(settings: Settings, catalog, contract) -> int:
    """Drop the customer tables and rebuild them from Kafka, as an operator would after a bad deploy."""
    for name in (f"log.{contract.name}", f"current.{contract.name}"):
        location = Path(catalog.load_table(name).location().removeprefix("file://"))
        catalog.drop_table(name)
        shutil.rmtree(location, ignore_errors=True)
    return drain(settings, IcebergSink(catalog, {contract.name: contract}))


def count_in_stream(settings: Settings, table: str, values: list[str]) -> int:
    needles = [v.encode() for v in values]
    return sum(1 for message in read_topic(settings, settings.topic(table))
               if message.value() and any(n in message.value() for n in needles))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--customers", type=int, default=5_000)
    parser.add_argument("--orders", type=int, default=40_000)
    parser.add_argument("--changes", type=int, default=20_000)
    args = parser.parse_args()
    report = run(args.customers, args.orders, args.changes)
    output = ROOT / "results" / "run.json"
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    checks = report["reconciliation"] + report["reconciliation_after_erasure"]
    erasure = report["erasure"]
    if not all(c["matches"] for c in checks) or erasure["files_with_values_after_replay"] \
            or erasure["files_with_values_after_erasure"] or erasure["stream_records_with_values_after_purge"]:
        raise SystemExit("FAILED: see the report above")


if __name__ == "__main__":
    main()

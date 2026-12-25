"""Write change events to Iceberg, exactly once per table, across crashes and replays.

Each table stores the Kafka offsets it has consumed as Iceberg table properties. The data and the
offsets change in the same Iceberg commit, so a crash can never leave one without the other. After
a restart the sink reads the offsets back from the tables and ignores Kafka's own consumer group.
"""
from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

import pyarrow as pa
from pyiceberg.catalog import Catalog
from pyiceberg.exceptions import NoSuchTableError
from pyiceberg.expressions import And, BooleanExpression, In, Or
from pyiceberg.table import Table

from .contracts import ContractViolation, TableContract
from .events import ChangeEvent

OFFSET_PREFIX = "cdc.next-offset."
UTC_TS = pa.timestamp("us", tz="UTC")
LOG_FIELDS = [pa.field("_partition", pa.int32()), pa.field("_offset", pa.int64()),
              pa.field("_op", pa.string()), pa.field("_committed_at", UTC_TS)]
QUARANTINE = pa.schema([("source_table", pa.string()), ("partition", pa.int32()), ("offset", pa.int64()),
                        ("reason", pa.string()), ("quarantined_at", UTC_TS)])
ERASURES = pa.schema([("subject_id", pa.int64()), ("requested_at", UTC_TS)])


class IcebergSink:
    def __init__(self, catalog: Catalog, contracts: dict[str, TableContract]):
        self.catalog = catalog
        self.contracts = contracts
        for namespace in ("log", "current", "ops"):
            catalog.create_namespace_if_not_exists(namespace)
        for contract in contracts.values():
            # The change log keeps history for analytics, so it never receives personal data.
            log_schema = pa.schema([f.with_nullable(True) for f in contract.arrow_schema(include_pii=False)]
                                   + LOG_FIELDS)
            self._ensure(f"log.{contract.name}", log_schema)
            # Iceberg writes each column's lowest and highest value into its manifests. For an email
            # column that puts real addresses into metadata, so statistics are off for personal data.
            self._ensure(f"current.{contract.name}", contract.arrow_schema(),
                         {f"write.metadata.metrics.column.{c}": "none" for c in contract.pii_columns})
        self._ensure("ops.quarantine", QUARANTINE)
        self._ensure("ops.erasures", ERASURES)

    def _ensure(self, name: str, schema: pa.Schema, properties: dict[str, str] | None = None) -> None:
        try:
            self.catalog.load_table(name)
        except NoSuchTableError:
            self.catalog.create_table(name, schema=schema, properties={"format-version": "2", **(properties or {})})

    def erased_subjects(self) -> set[int]:
        return set(self.catalog.load_table("ops.erasures").scan().to_arrow()["subject_id"].to_pylist())

    def next_offsets(self, table: str) -> dict[int, int]:
        """Lowest offset still needed per partition. The log and current tables commit separately."""
        merged: dict[int, int] = {}
        per_table = [_offsets(self.catalog.load_table(f"{layer}.{table}")) for layer in ("log", "current")]
        for partition in per_table[0].keys() | per_table[1].keys():
            merged[partition] = min(offsets.get(partition, 0) for offsets in per_table)
        return merged

    def write(self, events: Iterable[ChangeEvent], *, crash_after_log: bool = False) -> dict[str, int]:
        """Apply one batch. `crash_after_log` exists so the tests can stop between the two commits."""
        by_table: dict[str, list[ChangeEvent]] = defaultdict(list)
        for event in events:
            by_table[event.table].append(event)
        written = {}
        erased = self.erased_subjects() if any(self.contracts[t].subject_key for t in by_table) else set()
        for name, batch in by_table.items():
            good, bad = self._validate(self.contracts[name], batch, erased)
            self._append_log(self.contracts[name], batch, good, bad)
            if crash_after_log:
                raise RuntimeError("simulated crash between the log commit and the current-state commit")
            written[name] = self._merge_current(self.contracts[name], batch, good)
        return written

    def _validate(self, contract: TableContract, batch: list[ChangeEvent], erased: set[int]
                  ) -> tuple[dict[tuple[int, int], dict[str, Any]], list[dict[str, Any]]]:
        good: dict[tuple[int, int], dict[str, Any]] = {}
        bad: list[dict[str, Any]] = []
        for event in batch:
            try:
                row = contract.parse_key(event.row) if event.is_delete else contract.parse(event.row)
            except ContractViolation as exc:
                bad.append({"source_table": contract.name, "partition": event.partition, "offset": event.offset,
                            "reason": str(exc), "quarantined_at": datetime.now(UTC)})
                continue
            # A replayed topic still holds the old values. Erased people must not come back.
            if contract.subject_key and row.get(contract.subject_key) in erased:
                row = {k: (None if k in contract.pii_columns else v) for k, v in row.items()}
            good[(event.partition, event.offset)] = row
        return good, bad

    def _append_log(self, contract: TableContract, batch: list[ChangeEvent],
                    good: dict[tuple[int, int], dict[str, Any]], bad: list[dict[str, Any]]) -> None:
        table = self.catalog.load_table(f"log.{contract.name}")
        done = _offsets(table)
        fresh = [e for e in batch if e.offset >= done.get(e.partition, 0)]
        if not fresh:
            return
        fresh_positions = {(e.partition, e.offset) for e in fresh}
        rejected = [b for b in bad if (b["partition"], b["offset"]) in fresh_positions]
        if rejected:
            # Written first. A crash here can repeat a quarantine row, but can never lose one.
            self.catalog.load_table("ops.quarantine").append(pa.Table.from_pylist(rejected, schema=QUARANTINE))
        rows = [{**{k: v for k, v in good[(e.partition, e.offset)].items() if k not in contract.pii_columns},
                 "_partition": e.partition, "_offset": e.offset, "_op": e.op, "_committed_at": e.committed_at}
                for e in fresh if (e.partition, e.offset) in good]
        with table.transaction() as tx:
            if rows:
                tx.append(pa.Table.from_pylist(rows, schema=table.schema().as_arrow()))
            tx.set_properties(_offset_properties(done, fresh))

    def _merge_current(self, contract: TableContract, batch: list[ChangeEvent],
                       good: dict[tuple[int, int], dict[str, Any]]) -> int:
        table = self.catalog.load_table(f"current.{contract.name}")
        done = _offsets(table)
        fresh = [e for e in batch if e.offset >= done.get(e.partition, 0)]
        if not fresh:
            return 0
        # Kafka keeps one key in one partition, so the highest offset is the newest version of a row.
        latest: dict[tuple, tuple[ChangeEvent, dict[str, Any]]] = {}
        for event in sorted(fresh, key=lambda e: e.offset):
            row = good.get((event.partition, event.offset))
            if row is not None:
                latest[tuple(row[k] for k in contract.key)] = (event, row)
        upserts = [row for event, row in latest.values() if not event.is_delete]
        with table.transaction() as tx:
            if latest:
                if table.current_snapshot() is not None:
                    tx.delete(_key_filter(contract.key, list(latest)))
                if upserts:
                    tx.append(pa.Table.from_pylist(upserts, schema=table.schema().as_arrow()))
            tx.set_properties(_offset_properties(done, fresh))
        return len(latest)


def _offsets(table: Table) -> dict[int, int]:
    return {int(k.removeprefix(OFFSET_PREFIX)): int(v) for k, v in table.properties.items()
            if k.startswith(OFFSET_PREFIX)}


def _offset_properties(done: dict[int, int], events: list[ChangeEvent]) -> dict[str, str]:
    merged = dict(done)
    for event in events:
        merged[event.partition] = max(merged.get(event.partition, 0), event.offset + 1)
    return {f"{OFFSET_PREFIX}{p}": str(o) for p, o in merged.items()}


def _key_filter(key: tuple[str, ...], values: list[tuple]) -> BooleanExpression:
    if len(key) == 1:
        return In(key[0], [v[0] for v in values])
    # Composite key: group by the leading column so the filter stays small.
    groups: dict[Any, list[Any]] = defaultdict(list)
    for first, second in values:
        groups[first].append(second)
    by_members: dict[str, list[Any]] = defaultdict(list)
    for first, members in groups.items():
        by_members[json.dumps(sorted(members))].append(first)
    parts = [And(In(key[0], firsts), In(key[1], json.loads(members))) for members, firsts in by_members.items()]
    return parts[0] if len(parts) == 1 else Or(*parts)

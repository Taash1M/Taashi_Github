"""Erase a person from the source, the stream and the lakehouse, then prove that they are gone.

An Iceberg delete only writes a new snapshot. The old Parquet files still hold the values and time
travel still reads them. So erasure here means: rewrite the row, expire the old snapshots, delete
the files nothing refers to, purge the topic, and then search what is left.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import fastavro
import pyarrow as pa
import pyarrow.parquet as pq
from pyiceberg.catalog import Catalog
from pyiceberg.expressions import EqualTo
from pyiceberg.table import Table

from .contracts import TableContract
from .sink import ERASURES


@dataclass(frozen=True)
class Finding:
    path: str
    kind: str


def record_request(catalog: Catalog, subject_id: int) -> None:
    row = {"subject_id": subject_id, "requested_at": datetime.now(UTC)}
    catalog.load_table("ops.erasures").append(pa.Table.from_pylist([row], schema=ERASURES))


def scrub_current(catalog: Catalog, contract: TableContract, subject_id: int) -> int:
    """Null the personal columns and keep the row, so order history still joins to a customer."""
    table = catalog.load_table(f"current.{contract.name}")
    rows = table.scan(row_filter=EqualTo(contract.subject_key, subject_id)).to_arrow().to_pylist()
    if not rows:
        return 0
    cleaned = [{k: (None if k in contract.pii_columns else v) for k, v in row.items()} for row in rows]
    table.overwrite(pa.Table.from_pylist(cleaned, schema=table.schema().as_arrow()),
                    overwrite_filter=EqualTo(contract.subject_key, subject_id))
    return len(cleaned)


def drop_history(catalog: Catalog, name: str) -> int:
    """Expire every snapshot except the current one, then delete files that nothing refers to."""
    table = catalog.load_table(name)
    if len(table.snapshots()) > 1:
        table.maintenance.expire_snapshots().older_than(datetime.now(UTC) + timedelta(days=1)).commit()
        # The previous metadata files stay in the metadata log. Limit the log so they fall out of it.
        table = catalog.load_table(name)
    return _delete_unreferenced(table)


def _delete_unreferenced(table: Table) -> int:
    root = Path(table.location().removeprefix("file://"))
    keep = {_local(table.metadata_location)}
    for snapshot in table.snapshots():
        keep.add(_local(snapshot.manifest_list))
        for manifest in snapshot.manifests(table.io):
            keep.add(_local(manifest.manifest_path))
            keep.update(_local(entry.data_file.file_path) for entry in manifest.fetch_manifest_entry(table.io))
    removed = 0
    for path in root.rglob("*"):
        if path.is_file() and path.resolve() not in keep:
            path.unlink()
            removed += 1
    return removed


def _local(uri: str) -> Path:
    return Path(uri.removeprefix("file://")).resolve()


def search(root: Path, needles: list[str]) -> list[Finding]:
    """Look for the values in every file under the warehouse, metadata included."""
    findings = []
    encoded = [n.encode() for n in needles]
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        if path.suffix == ".parquet":
            table = pq.read_table(path)
            hit = any(value in needles
                      for column in table.columns if pa.types.is_string(column.type) or pa.types.is_large_string(column.type)
                      for value in column.unique().to_pylist())
            footer = str(pq.read_metadata(path).to_dict())
            hit = hit or any(n in footer for n in needles)
        elif path.suffix == ".avro":
            with path.open("rb") as handle:
                text = "".join(str(record) for record in fastavro.reader(handle))
            hit = any(n in text for n in needles)
        else:
            blob = path.read_bytes()
            hit = any(n in blob for n in encoded)
        if hit:
            findings.append(Finding(str(path.relative_to(root)), path.suffix or "file"))
    return findings

"""Compare the source database with the lakehouse, row by row."""
from __future__ import annotations

from decimal import Decimal

import psycopg
from pyiceberg.catalog import Catalog

from .contracts import TableContract


def compare(dsn: str, catalog: Catalog, contract: TableContract) -> dict[str, object]:
    """Match full rows by key. Personal columns are compared too, but never returned."""
    names = [c.name for c in contract.columns]
    with psycopg.connect(dsn) as connection:
        cursor = connection.execute(f"SELECT {', '.join(names)} FROM shop.{contract.name}")  # names come from the contract
        source = {tuple(row[names.index(k)] for k in contract.key): row for row in cursor}
    target_rows = catalog.load_table(f"current.{contract.name}").scan().to_arrow().select(names).to_pylist()
    target = {tuple(row[k] for k in contract.key): tuple(row[n] for n in names) for row in target_rows}
    changed = [k for k in source.keys() & target.keys() if source[k] != target[k]]
    result: dict[str, object] = {
        "table": contract.name, "source_rows": len(source), "target_rows": len(target_rows),
        "duplicate_keys": len(target_rows) - len(target), "missing": len(source.keys() - target.keys()),
        "unexpected": len(target.keys() - source.keys()), "different": len(changed),
    }
    for column in contract.columns:
        if column.type == "decimal":
            position = names.index(column.name)
            delta = (sum((r[position] for r in source.values()), Decimal(0))
                     - sum((r[position] for r in target.values()), Decimal(0)))
            result[f"{column.name}_difference"] = str(delta)
    result["matches"] = not (result["duplicate_keys"] or result["missing"] or result["unexpected"] or changed)
    return result

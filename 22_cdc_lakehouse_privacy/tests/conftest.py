import json
import sys
from pathlib import Path

import pytest
from pyiceberg.catalog import load_catalog

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cdc_lakehouse.contracts import load_contracts  # noqa: E402
from cdc_lakehouse.events import decode  # noqa: E402
from cdc_lakehouse.sink import IcebergSink  # noqa: E402

BASE = {
    "customers": {"customer_id": 1, "email": "ada@example.com", "full_name": "Ada Example", "phone": "+1-555-0100",
                  "region": "emea", "segment": "business", "updated_at": "2026-10-01T00:00:00Z"},
    "orders": {"order_id": 10, "customer_id": 1, "status": "placed", "currency": "USD",
               "ordered_at": "2026-10-01T00:00:00Z", "updated_at": "2026-10-01T00:00:00Z"},
    "order_lines": {"order_id": 10, "line_no": 1, "sku": "SKU-1", "quantity": 2, "unit_price": "9.99"},
}


def message(table, op="c", **changes):
    row = {**BASE[table], **changes}
    body = {"op": op, "before": row if op == "d" else None, "after": None if op == "d" else row,
            "source": {"table": table, "ts_ms": 1_790_000_000_000}}
    return json.dumps(body).encode()


def event(table, offset, op="c", partition=0, **changes):
    return decode(partition, offset, message(table, op, **changes))


@pytest.fixture
def contracts():
    return load_contracts(ROOT / "contracts" / "shop.yml")


@pytest.fixture
def lake(tmp_path, contracts):
    (tmp_path / "data").mkdir()
    catalog = load_catalog("test", type="sql", uri=f"sqlite:///{tmp_path}/catalog.db",
                           warehouse=f"file://{tmp_path}/data")
    return catalog, IcebergSink(catalog, contracts), tmp_path


def rows(catalog, name):
    return catalog.load_table(name).scan().to_arrow().to_pylist()

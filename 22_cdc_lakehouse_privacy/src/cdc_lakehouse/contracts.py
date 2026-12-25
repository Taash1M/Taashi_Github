"""Load table contracts and turn them into Arrow schemas and row checks."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import pyarrow as pa
import yaml

ARROW_TYPES = {
    "long": pa.int64(),
    "string": pa.string(),
    "decimal": pa.decimal128(12, 2),
    "timestamp": pa.timestamp("us", tz="UTC"),
}


class ContractViolation(ValueError):
    """A row that the contract does not allow. The message names the column and the rule."""


@dataclass(frozen=True)
class Column:
    name: str
    type: str
    required: bool = False
    pii: bool = False
    allowed: tuple[str, ...] = ()
    min: float | None = None

    def parse(self, value: Any) -> Any:
        if value is None:
            if self.required:
                raise ContractViolation(f"{self.name}: required value is missing")
            return None
        try:
            if self.type == "long":
                parsed: Any = int(value)
            elif self.type == "decimal":
                parsed = Decimal(str(value)).quantize(Decimal("0.01"))
            elif self.type == "timestamp":
                parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00")).astimezone(UTC)
            else:
                parsed = str(value)
        except (ValueError, InvalidOperation) as exc:
            raise ContractViolation(f"{self.name}: not a valid {self.type}") from exc
        if self.allowed and parsed not in self.allowed:
            raise ContractViolation(f"{self.name}: value is not in the allowed list")
        if self.min is not None and parsed < self.min:
            raise ContractViolation(f"{self.name}: value is below {self.min}")
        return parsed


@dataclass(frozen=True)
class TableContract:
    name: str
    key: tuple[str, ...]
    columns: tuple[Column, ...]
    subject_key: str | None = None

    @property
    def pii_columns(self) -> tuple[str, ...]:
        return tuple(c.name for c in self.columns if c.pii)

    def arrow_schema(self, *, include_pii: bool = True) -> pa.Schema:
        return pa.schema([pa.field(c.name, ARROW_TYPES[c.type], nullable=c.name not in self.key)
                          for c in self.columns if include_pii or not c.pii])

    def parse(self, row: dict[str, Any]) -> dict[str, Any]:
        """Return typed values for contract columns. Unknown source columns are dropped, not stored."""
        return {c.name: c.parse(row.get(c.name)) for c in self.columns}

    def parse_key(self, row: dict[str, Any]) -> dict[str, Any]:
        return {c.name: c.parse(row.get(c.name)) for c in self.columns if c.name in self.key}


def load_contracts(path: Path) -> dict[str, TableContract]:
    document = yaml.safe_load(path.read_text())
    contracts = {}
    for name, body in document["tables"].items():
        columns = tuple(
            Column(name=col, type=spec["type"], required=spec.get("required", False), pii=spec.get("pii", False),
                   allowed=tuple(spec.get("allowed", ())), min=spec.get("min"))
            for col, spec in body["columns"].items())
        missing = set(body["key"]) - {c.name for c in columns}
        if missing:
            raise ValueError(f"{name}: key columns {sorted(missing)} are not declared")
        if any(c.pii for c in columns) and not body.get("subject_key"):
            raise ValueError(f"{name}: a table with personal data needs a subject_key, or it cannot be erased")
        contracts[name] = TableContract(name, tuple(body["key"]), columns, body.get("subject_key"))
    return contracts

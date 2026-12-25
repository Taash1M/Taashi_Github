"""Decode Debezium messages into change events."""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

OPERATIONS = {"r": "snapshot", "c": "insert", "u": "update", "d": "delete"}


@dataclass(frozen=True)
class ChangeEvent:
    table: str
    partition: int
    offset: int
    op: str
    row: dict[str, Any]
    committed_at: datetime

    @property
    def is_delete(self) -> bool:
        return self.op == "delete"


def decode(partition: int, offset: int, value: bytes | None) -> ChangeEvent | None:
    """Return a change event, or None for tombstones and messages that carry no row change."""
    if value is None:
        return None
    message = json.loads(value)
    if message.get("op") not in OPERATIONS:
        return None
    op = OPERATIONS[message["op"]]
    source = message["source"]
    row = message["before"] if op == "delete" else message["after"]
    return ChangeEvent(table=source["table"], partition=partition, offset=offset, op=op, row=row,
                       committed_at=datetime.fromtimestamp(source["ts_ms"] / 1000, tz=UTC))

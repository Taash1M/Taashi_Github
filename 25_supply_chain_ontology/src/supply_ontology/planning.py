"""Work out when each customer order can be built, and what a change does to that."""
from __future__ import annotations

import json
from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass
from datetime import date

import duckdb

from .model import Store

NEVER = date(9999, 1, 1)

# Bought parts needed for one unit of each made part, through every level of the bill of materials.
EXPLODE = """
with recursive tree(top, part, quantity, path) as (
    select parent_id, child_id, quantity, [parent_id, child_id] from bom
    union all
    select t.top, b.child_id, t.quantity * b.quantity, list_append(t.path, b.child_id)
    from tree as t inner join bom as b on b.parent_id = t.part
    where not list_contains(t.path, b.child_id)
)
select top, part, cast(sum(quantity) as bigint)
from tree where part not in (select parent_id from bom) group by top, part order by top, part
"""

# The plain graph question: which orders contain this part at all?
ORDERS_THAT_CONTAIN = """
with recursive up(part) as (
    select ? union select b.parent_id from up inner join bom as b on b.child_id = up.part
)
select order_id from orders where part_id in (select part from up) order by order_id
"""


@dataclass(frozen=True)
class Promise:
    order_id: str
    ready: date
    late: bool
    dollars: int
    waiting_for: str


class Planner:
    """Keeps the parts of the plan that a scenario does not change, so that many can be compared quickly."""

    def __init__(self, store: Store):
        self.connection = duckdb.connect()
        self.connection.execute("create table bom(parent_id varchar, child_id varchar, quantity integer)")
        self.connection.executemany("insert into bom values (?, ?, ?)", [
            (b["parent_id"], b["child_id"], b["quantity"]) for b in store.all("BomLine")])
        self.connection.execute("create table orders(order_id varchar, part_id varchar)")
        self.connection.executemany("insert into orders values (?, ?)", [
            (o["order_id"], o["part_id"]) for o in store.all("CustomerOrder")])
        self.needs: dict[str, dict[str, int]] = defaultdict(dict)
        for top, part, quantity in self.connection.execute(EXPLODE).fetchall():
            self.needs[top][part] = quantity
        self.on_hand = {p["part_id"]: p["on_hand"] for p in store.all("Part")}

    def orders_that_contain(self, part_id: str) -> list[str]:
        return [row[0] for row in self.connection.execute(ORDERS_THAT_CONTAIN, [part_id]).fetchall()]

    def due_during_the_gap(self, store: Store, part_id: str, was: date, now: date) -> list[str]:
        """The usual spreadsheet shortcut: orders with this part that are due between the old and the new arrival."""
        contain = set(self.orders_that_contain(part_id))
        return [o["order_id"] for o in store.all("CustomerOrder") if o["order_id"] in contain and was <= o["due"] < now]

    def plan(self, store: Store, today: date) -> dict[str, Promise]:
        """Give parts to orders in rank order. An order is ready when its last part arrives."""
        arrivals: dict[str, list[tuple[date, int]]] = defaultdict(list)
        for shipment in store.all("Shipment"):
            arrivals[shipment["part_id"]].append((max(shipment["arrives"], today), shipment["quantity"]))
        supply: dict[str, tuple[list[int], list[date]]] = {}
        for part, stock in self.on_hand.items():
            total, totals, days = stock, [stock], [today]
            for day, quantity in sorted(arrivals[part]):
                total += quantity
                totals.append(total)
                days.append(day)
            supply[part] = (totals, days)
        promised: dict[str, int] = defaultdict(int)
        promises = {}
        for order in sorted(store.all("CustomerOrder"), key=lambda o: (o["rank"], o["order_id"])):
            swaps = json.loads(order["swaps"])
            needs: dict[str, int] = defaultdict(int)
            for part, per_unit in self.needs[order["part_id"]].items():
                needs[swaps.get(part, part)] += per_unit * order["quantity"]
            ready, waiting_for = today, ""
            for part, quantity in needs.items():
                promised[part] += quantity
                totals, days = supply[part]
                position = bisect_left(totals, promised[part])
                arrives = days[position] if position < len(days) else NEVER
                if arrives > ready:
                    ready, waiting_for = arrives, part
            promises[order["order_id"]] = Promise(order["order_id"], ready, ready > order["due"], order["dollars"], waiting_for)
        return promises


def newly_late(before: dict[str, Promise], after: dict[str, Promise]) -> list[Promise]:
    return sorted((p for k, p in after.items() if p.late and not before[k].late), key=lambda p: -p.dollars)


def late_dollars(plan: dict[str, Promise]) -> int:
    return sum(p.dollars for p in plan.values() if p.late)

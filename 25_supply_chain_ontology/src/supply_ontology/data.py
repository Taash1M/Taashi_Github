"""A made-up maker of test equipment: suppliers, parts, a three-level bill of materials and open orders."""
from __future__ import annotations

import random
from datetime import date, timedelta

from .model import Ontology, Store

TODAY = date(2026, 12, 1)


def build_store(seed: int = 7, *, bought: int = 240, assemblies: int = 60, products: int = 40, orders: int = 1_500) -> Store:
    rng = random.Random(seed)
    store = Store(Ontology.load())
    store.load("Supplier", ({"supplier_id": f"SUP-{i:02d}", "name": f"Supplier {i}", "region": rng.choice(["AMER", "EMEA", "APAC"])}
                            for i in range(30)))
    b, a, p = ([f"{prefix}-{i:03d}" for i in range(n)] for prefix, n in (("B", bought), ("A", assemblies), ("P", products)))
    bom = [(parent, child, rng.randint(1, 4)) for parent in a for child in rng.sample(b, rng.randint(3, 6))]
    bom += [(parent, child, rng.randint(1, 2)) for parent in p for child in [*rng.sample(a, rng.randint(2, 4)), *rng.sample(b, 2)]]
    store.load("BomLine", ({"bom_id": f"BOM-{i:04d}", "parent_id": x, "child_id": y, "quantity": q}
                           for i, (x, y, q) in enumerate(bom)))
    # Weekly demand per bought part, so that stock and shipments roughly match it.
    children: dict[str, list[tuple[str, int]]] = {}
    for parent, child, quantity in bom:
        children.setdefault(parent, []).append((child, quantity))

    def explode(part: str, quantity: int, need: dict[str, int]) -> None:
        if part not in children:
            need[part] = need.get(part, 0) + quantity
        for child, per_unit in children.get(part, []):
            explode(child, quantity * per_unit, need)

    store.load("Customer", ({"customer_id": f"C-{i:03d}", "name": f"Customer {i}", "tier": rng.choices([1, 2, 3], (1, 3, 6))[0]}
                            for i in range(120)))
    tiers = {c["customer_id"]: c["tier"] for c in store.all("Customer")}
    rows, demand = [], {}
    for number in range(orders):
        customer, product, quantity = rng.choice(list(tiers)), rng.choice(p), rng.randint(1, 12)
        due = TODAY + timedelta(days=rng.randint(5, 90))
        explode(product, quantity, demand)
        rows.append({"order_id": f"SO-{number:05d}", "customer_id": customer, "part_id": product, "quantity": quantity, "due": due,
                     "dollars": quantity * rng.randint(400, 2_500), "rank": 0, "swaps": "{}"})
    rows.sort(key=lambda o: (o["due"], tiers[o["customer_id"]], o["order_id"]))
    store.load("CustomerOrder", ({**row, "rank": rank} for rank, row in enumerate(rows)))

    shipments = []
    for part in b:
        need = max(demand.get(part, 0), 20)
        for week in range(2, 12, 2):
            shipments.append({"shipment_id": f"SH-{len(shipments):05d}", "part_id": part,
                              "supplier_id": f"SUP-{rng.randrange(30):02d}",
                              "quantity": round(need * rng.uniform(0.16, 0.22)),
                              "arrives": TODAY + timedelta(days=week * 7 - rng.randint(0, 6)),
                              "expedited_days": 0, "expedite_dollars_per_day": rng.randint(300, 3_000)})
    store.load("Shipment", shipments)
    store.load("Part", [{"part_id": x, "name": f"Bought part {x}", "made_in_house": False,
                         "on_hand": round(max(demand.get(x, 0), 20) * rng.uniform(0.16, 0.28))} for x in b]
               + [{"part_id": x, "name": f"Assembly {x}", "made_in_house": True, "on_hand": 0} for x in (*a, *p)])
    store.load("Substitute", ({"substitute_id": f"SUB-{i:03d}", "part_id": x, "replacement_id": y, "approved": rng.random() < 0.7}
                              for i, (x, y) in enumerate(zip(rng.sample(b, 120), rng.sample(b, 120), strict=True)) if x != y))
    store.check_links()
    return store

"""Delay shipments one at a time, measure the damage, look for a response and save the numbers."""
from __future__ import annotations

import json
import time
from collections import Counter
from pathlib import Path

from .actions import Desk, User
from .data import TODAY, build_store
from .planning import Planner, late_dollars, newly_late
from .respond import exhaustive, greedy, options

RESULTS = Path(__file__).resolve().parents[2] / "results"
DELAY = 21


def study(seed: int, how_many: int) -> dict:
    store = build_store(seed)
    planner, desk = Planner(store), Desk(store)
    before = planner.plan(store, TODAY)
    shipments = sorted(store.all("Shipment"), key=lambda s: s["shipment_id"])
    cases = []
    for shipment in shipments[:: len(shipments) // how_many][:how_many]:
        event = desk.scenario()
        event.apply(User("demo", "planner"), "report_delay", shipment_id=shipment["shipment_id"], days=DELAY)
        after = planner.plan(event.store, TODAY)
        late = newly_late(before, after)
        hurt = {p.order_id for p in late}
        moved_to = event.store.get("Shipment", shipment["shipment_id"])["arrives"]
        contain = set(planner.orders_that_contain(shipment["part_id"]))
        shortcut = set(planner.due_during_the_gap(store, shipment["part_id"], shipment["arrives"], moved_to))
        case = {"shipment": shipment["shipment_id"], "part": shipment["part_id"], "late": len(hurt), "contain": len(contain),
                "shortcut": len(shortcut), "contain_missed": len(hurt - contain), "shortcut_missed": len(hurt - shortcut)}
        if late:
            choices = options(event.store, late, shipment["shipment_id"])
            score, chosen, _ = greedy(planner, event, choices, TODAY)
            cost = sum(o.cost for o in chosen)
            baseline = late_dollars(before)
            case |= {"damage": late_dollars(after) - baseline, "left": score - cost - baseline, "cost": cost,
                     "actions": [o.action for o in chosen]}
            if len(choices) <= 7:
                case["gap_to_best"] = score - exhaustive(planner, event, choices, TODAY)
        cases.append(case)
    hit = [c for c in cases if c["late"]]
    checked = [c["gap_to_best"] for c in hit if "gap_to_best" in c]
    worst = max(hit, key=lambda c: c["damage"])
    return {
        "orders": len(before), "late_before_any_delay": sum(p.late for p in before.values()),
        "shipments_delayed": len(cases), "delay_days": DELAY, "delays_that_made_an_order_late": len(hit),
        "orders_made_late": sum(c["late"] for c in cases),
        "orders_that_contain_the_part": {"flagged": sum(c["contain"] for c in cases),
                                         "missed": sum(c["contain_missed"] for c in cases)},
        "orders_due_during_the_gap": {"flagged": sum(c["shortcut"] for c in cases),
                                      "missed": sum(c["shortcut_missed"] for c in cases)},
        "response": {
            "late_dollars_without": sum(c["damage"] for c in hit), "late_dollars_with": sum(c["left"] for c in hit),
            "cost_of_actions": sum(c["cost"] for c in hit), "cases_with_no_action_worth_taking": sum(not c["actions"] for c in hit),
            "actions_used": dict(Counter(a for c in hit for a in c["actions"]))},
        "greedy_check": {"cases_small_enough_to_try_everything": len(checked),
                         "greedy_found_the_best": sum(g == 0 for g in checked),
                         "largest_gap_dollars": max(checked, default=0)},
        "worst_case": worst,
    }


def main() -> None:
    started = time.perf_counter()
    report = study(seed=7, how_many=240)
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "study.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    print(f"took {time.perf_counter() - started:.1f} seconds")


if __name__ == "__main__":
    main()

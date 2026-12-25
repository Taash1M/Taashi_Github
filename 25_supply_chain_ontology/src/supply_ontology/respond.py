"""Look for the cheapest set of actions that gets late orders back on time."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from itertools import combinations

from .actions import Desk, User
from .model import OntologyError, Store
from .planning import Planner, Promise, late_dollars

BUYER, PLANNER_ROLE = User("scenario", "buyer"), User("scenario", "planner")
SUBSTITUTE_COST = 400  # engineering and paperwork for one order


@dataclass(frozen=True)
class Option:
    action: str
    parameters: tuple[tuple[str, object], ...]
    cost: int

    def apply(self, desk: Desk) -> None:
        desk.apply(BUYER if self.action == "expedite_shipment" else PLANNER_ROLE, self.action, **dict(self.parameters))


def options(store: Store, late: list[Promise], shipment_id: str) -> list[Option]:
    shipment = store.get("Shipment", shipment_id)
    found = [Option("expedite_shipment", (("shipment_id", shipment_id), ("days", days)),
                    days * shipment["expedite_dollars_per_day"]) for days in (3, 7, 14)]
    for substitute in store.follow_back("substitute_part", shipment["part_id"]):
        if substitute["approved"]:
            found += [Option("use_substitute", (("order_id", p.order_id), ("substitute_id", substitute["substitute_id"])),
                             SUBSTITUTE_COST) for p in late]
    return found


def value(planner: Planner, desk: Desk, chosen: tuple[Option, ...], today: date) -> tuple[int, Desk] | None:
    """Dollars of late orders plus the cost of the actions. Lower is better."""
    trial = desk.scenario()
    try:
        for option in chosen:
            option.apply(trial)
    except OntologyError:
        return None
    return late_dollars(planner.plan(trial.store, today)) + sum(o.cost for o in chosen), trial


def greedy(planner: Planner, desk: Desk, candidates: list[Option], today: date) -> tuple[int, tuple[Option, ...], Desk]:
    """Add the action that helps most, until nothing helps."""
    chosen: tuple[Option, ...] = ()
    best, trial = value(planner, desk, (), today)
    while True:
        tries = [(v, (*chosen, c)) for c in candidates if c not in chosen
                 and (v := value(planner, desk, (*chosen, c), today)) is not None]
        if not tries:
            return best, chosen, trial
        (score, scenario), actions = min(tries, key=lambda t: t[0][0])
        if score >= best:
            return best, chosen, trial
        best, chosen, trial = score, actions, scenario


def exhaustive(planner: Planner, desk: Desk, candidates: list[Option], today: date) -> int:
    """Try every combination. Only for small cases, to check how good the greedy answer is."""
    scores = (value(planner, desk, combo, today) for size in range(len(candidates) + 1)
              for combo in combinations(candidates, size))
    return min(score[0] for score in scores if score is not None)



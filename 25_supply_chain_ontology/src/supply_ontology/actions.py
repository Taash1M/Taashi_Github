"""The only code that changes objects. Every action checks who asks, what they ask and what it would do."""
from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from .model import OntologyError, Store

MOST_DAYS_EXPEDITED = 14
Change = tuple[str, dict[str, Any]]


@dataclass(frozen=True)
class User:
    name: str
    role: str


def report_delay(store: Store, shipment_id: str, days: int) -> list[Change]:
    if not 1 <= days <= 120:
        raise OntologyError("a delay has to be between 1 and 120 days")
    shipment = store.get("Shipment", shipment_id)
    return [("Shipment", {**shipment, "arrives": shipment["arrives"] + timedelta(days=days)})]


def expedite_shipment(store: Store, shipment_id: str, days: int) -> list[Change]:
    shipment = store.get("Shipment", shipment_id)
    total = shipment["expedited_days"] + days
    if days < 1 or total > MOST_DAYS_EXPEDITED:
        raise OntologyError(f"a shipment can be brought forward by {MOST_DAYS_EXPEDITED} days in total")
    return [("Shipment", {**shipment, "arrives": shipment["arrives"] - timedelta(days=days), "expedited_days": total})]


def use_substitute(store: Store, order_id: str, substitute_id: str) -> list[Change]:
    order, substitute = store.get("CustomerOrder", order_id), store.get("Substitute", substitute_id)
    if not substitute["approved"]:
        raise OntologyError("engineering has not approved this replacement")
    swaps = json.loads(order["swaps"])
    if substitute["part_id"] in swaps:
        raise OntologyError("this order already uses a replacement for that part")
    swaps[substitute["part_id"]] = substitute["replacement_id"]
    return [("CustomerOrder", {**order, "swaps": json.dumps(swaps, sort_keys=True)})]


FUNCTIONS: dict[str, Callable[..., list[Change]]] = {
    f.__name__: f for f in (report_delay, expedite_shipment, use_substitute)}


@dataclass
class Desk:
    """Applies actions to a store and remembers them, so a scenario can be replayed on the real data."""
    store: Store
    history: list[dict[str, Any]] = field(default_factory=list)

    def apply(self, user: User, action: str, **parameters: Any) -> None:
        definition = self.store.ontology.actions.get(action)
        if definition is None:
            raise OntologyError(f"there is no action called {action}")
        if user.role not in definition.roles:
            raise OntologyError(f"a {user.role} may not use {action}")
        if parameters.keys() != definition.parameters.keys():
            raise OntologyError(f"{action} needs exactly these parameters: {', '.join(definition.parameters)}")
        for name, wanted in definition.parameters.items():
            if type(parameters[name]) is not wanted:
                raise OntologyError(f"{action}.{name}: expected {wanted.__name__}")
        changes = FUNCTIONS[action](self.store, **parameters)
        if outside := {kind for kind, _ in changes} - set(definition.edits):
            raise OntologyError(f"{action} tried to edit {sorted(outside)}, which it does not declare")
        before = [self.store.get(kind, row[self.store.ontology.objects[kind].key]) for kind, row in changes]
        for kind, row in changes:
            self.store._put(kind, row)
        self.history.append({"user": user.name, "role": user.role, "action": action, "parameters": parameters,
                             "before": before, "after": [row for _, row in changes]})

    def scenario(self) -> Desk:
        return Desk(self.store.scenario())

    def adopt(self, scenario: Desk, approver: User) -> int:
        """Replay a scenario on this store. Each action is checked again, against the data as it is now."""
        if approver.role != "manager":
            raise OntologyError("only a manager can adopt a scenario")
        trial = self.scenario()
        for step in scenario.history:
            trial.apply(User(step["user"], step["role"]), step["action"], **step["parameters"])
        for step in scenario.history:
            self.apply(User(step["user"], step["role"]), step["action"], **step["parameters"])
        return len(scenario.history)

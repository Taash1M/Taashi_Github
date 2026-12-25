"""Read ontology.yml and hold typed objects that follow it."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import yaml

TYPES = {"string": str, "integer": int, "boolean": bool, "date": date}
DEFINITION = Path(__file__).resolve().parents[2] / "ontology.yml"


class OntologyError(ValueError):
    """The data or the request does not fit the ontology."""


@dataclass(frozen=True)
class ObjectType:
    name: str
    key: str
    properties: dict[str, type]


@dataclass(frozen=True)
class LinkType:
    name: str
    source: str
    property: str
    target: str


@dataclass(frozen=True)
class ActionType:
    name: str
    description: str
    roles: tuple[str, ...]
    edits: tuple[str, ...]
    parameters: dict[str, type]


@dataclass(frozen=True)
class Ontology:
    objects: dict[str, ObjectType]
    links: dict[str, LinkType]
    actions: dict[str, ActionType]

    @classmethod
    def load(cls, path: Path = DEFINITION) -> Ontology:
        raw = yaml.safe_load(path.read_text())
        objects = {n: ObjectType(n, b["key"], {p: TYPES[t] for p, t in b["properties"].items()})
                   for n, b in raw["objects"].items()}
        links = {n: LinkType(n, b["from"], b["property"], b["to"]) for n, b in raw["links"].items()}
        actions = {n: ActionType(n, b["description"], tuple(b["roles"]), tuple(b["edits"]),
                                 {p: TYPES[t] for p, t in b["parameters"].items()}) for n, b in raw["actions"].items()}
        for kind in objects.values():
            if kind.key not in kind.properties:
                raise OntologyError(f"{kind.name}: key {kind.key} is not a property")
        for link in links.values():
            if link.source not in objects or link.target not in objects:
                raise OntologyError(f"{link.name}: links two object types that must both exist")
            if link.property not in objects[link.source].properties:
                raise OntologyError(f"{link.name}: {link.source} has no property {link.property}")
        for action in actions.values():
            if unknown := set(action.edits) - objects.keys():
                raise OntologyError(f"{action.name}: edits unknown types {sorted(unknown)}")
        return cls(objects, links, actions)


class Store:
    """Objects by type and key. A scenario is a store that keeps its edits to itself."""

    def __init__(self, ontology: Ontology, parent: Store | None = None):
        self.ontology = ontology
        self.parent = parent
        self._rows: dict[str, dict[str, dict[str, Any]]] = {name: {} for name in ontology.objects}

    def load(self, kind: str, rows: Iterable[dict[str, Any]]) -> None:
        for row in rows:
            self._put(kind, row)

    def check_links(self) -> None:
        for link in self.ontology.links.values():
            targets = {row[self.ontology.objects[link.target].key] for row in self.all(link.target)}
            for row in self.all(link.source):
                if row[link.property] not in targets:
                    raise OntologyError(f"{link.name}: {row[link.property]!r} does not exist")

    def _put(self, kind: str, row: dict[str, Any]) -> None:
        definition = self.ontology.objects[kind]
        if row.keys() != definition.properties.keys():
            raise OntologyError(f"{kind}: properties do not match the ontology")
        for name, wanted in definition.properties.items():
            if type(row[name]) is not wanted:
                raise OntologyError(f"{kind}.{name}: expected {wanted.__name__}, got {type(row[name]).__name__}")
        self._rows[kind][row[definition.key]] = dict(row)

    def get(self, kind: str, key: str) -> dict[str, Any]:
        if key in self._rows[kind]:
            return dict(self._rows[kind][key])
        if self.parent is not None:
            return self.parent.get(kind, key)
        raise OntologyError(f"there is no {kind} {key!r}")

    def all(self, kind: str) -> list[dict[str, Any]]:
        merged = {} if self.parent is None else {r[self.ontology.objects[kind].key]: r for r in self.parent.all(kind)}
        merged.update(self._rows[kind])
        return [dict(row) for row in merged.values()]

    def follow(self, link: str, key: str) -> dict[str, Any]:
        """From one object to the one it points at, such as a shipment to its supplier."""
        definition = self.ontology.links[link]
        return self.get(definition.target, self.get(definition.source, key)[definition.property])

    def follow_back(self, link: str, key: str) -> list[dict[str, Any]]:
        """From one object to everything that points at it, such as a part to its shipments."""
        definition = self.ontology.links[link]
        return [row for row in self.all(definition.source) if row[definition.property] == key]

    def scenario(self) -> Store:
        return Store(self.ontology, parent=self)

    def edits(self) -> dict[str, list[str]]:
        return {kind: sorted(rows) for kind, rows in self._rows.items() if rows}

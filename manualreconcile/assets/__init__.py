"""Physical asset snapshots and authoritative component identities."""

from dataclasses import dataclass
import json
from pathlib import Path
import re
from types import MappingProxyType
from typing import Mapping


def firmware(value: str) -> tuple[int, int, int]:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value):
        raise ValueError("firmware must contain three numeric parts")
    major, minor, patch = value.split(".")
    return int(major), int(minor), int(patch)


@dataclass(frozen=True)
class Component:
    slot: str
    role: str
    model: str
    name: str
    firmware: str
    serial: int
    options: Mapping[str, str]

    def describe(self) -> dict:
        return {
            "slot": self.slot, "role": self.role, "model": self.model,
            "name": self.name, "firmware": self.firmware, "serial": self.serial,
            "options": dict(self.options),
        }


@dataclass(frozen=True)
class Snapshot:
    id: str
    label: str
    components: tuple[Component, ...]

    def describe(self) -> dict:
        return {"id": self.id, "label": self.label,
                "components": [item.describe() for item in self.components]}


class SnapshotCatalog:
    def __init__(self, snapshots: list[Snapshot]):
        self._snapshots = {item.id: item for item in snapshots}
        if len(self._snapshots) != len(snapshots):
            raise ValueError("duplicate snapshot ID")

    @classmethod
    def load(cls, path: Path):
        snapshots = []
        for row in json.loads(path.read_text(encoding="utf-8")):
            components = []
            slots = set()
            for item in row["components"]:
                firmware(item["firmware"])
                if item["slot"] in slots or not item["slot"] or type(item["serial"]) is not int:
                    raise ValueError("invalid component identity")
                slots.add(item["slot"])
                options = MappingProxyType(item["options"])
                components.append(Component(**{**item, "options": options}))
            if sum(item.role == "host" for item in components) != 1:
                raise ValueError("a snapshot needs exactly one host")
            snapshots.append(Snapshot(row["id"], row["label"], tuple(components)))
        return cls(snapshots)

    def list(self) -> list[dict]:
        return [snapshot.describe() for snapshot in self._snapshots.values()]

    def get(self, snapshot_id: str) -> Snapshot:
        return self._snapshots[snapshot_id]

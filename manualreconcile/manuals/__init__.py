"""Publication catalog and exact location lookup."""

from dataclasses import dataclass
import json
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from ..assets import firmware


@dataclass(frozen=True)
class Applicability:
    model: str
    role: str
    min_firmware: tuple[int, int, int]
    max_firmware: tuple[int, int, int]
    min_serial: int
    max_serial: int
    options: Mapping[str, str]


@dataclass(frozen=True)
class Passage:
    id: str
    publication: str
    edition: str
    page: int
    section: str
    paragraph: int
    text: str
    operation: str
    action: str
    group: str
    scope: Applicability
    supersedes: tuple[str, ...]

    def citation(self) -> dict:
        return {
            "id": self.id, "publication": self.publication, "edition": self.edition,
            "page": self.page, "section": self.section, "paragraph": self.paragraph,
            "quote": self.text,
        }


class ManualCatalog:
    def __init__(self, passages: list[Passage]):
        self._passages = {item.id: item for item in passages}
        if len(self._passages) != len(passages):
            raise ValueError("duplicate passage ID")
        locations = set()
        self._operations: dict[str, list[Passage]] = {}
        for item in passages:
            key = (item.publication, item.edition, item.page, item.section, item.paragraph)
            if key in locations:
                raise ValueError("duplicate publication location")
            locations.add(key)
            self._operations.setdefault(item.operation, []).append(item)
            for target_id in item.supersedes:
                target = self._passages.get(target_id)
                if (target is None or target is item or target.supersedes
                        or (target.scope.model, target.scope.role, target.operation, target.group)
                        != (item.scope.model, item.scope.role, item.operation, item.group)):
                    raise ValueError(f"invalid correction target: {target_id}")

    @classmethod
    def load(cls, path: Path):
        passages = []
        for row in json.loads(path.read_text(encoding="utf-8")):
            raw = row.pop("scope")
            scope = Applicability(
                raw["model"], raw["role"], firmware(raw["min_firmware"]),
                firmware(raw["max_firmware"]), raw["min_serial"], raw["max_serial"],
                MappingProxyType(raw.get("options", {})),
            )
            if scope.min_firmware > scope.max_firmware or scope.min_serial > scope.max_serial:
                raise ValueError("reversed applicability range")
            supersedes = tuple(row.pop("supersedes", ()))
            passages.append(Passage(**row, scope=scope, supersedes=supersedes))
        return cls(passages)

    def operations(self) -> list[str]:
        return sorted(self._operations)

    def for_operation(self, operation: str) -> tuple[Passage, ...]:
        return tuple(self._operations.get(operation, ()))

    def locate(self, passage_id: str) -> Passage:
        return self._passages[passage_id]

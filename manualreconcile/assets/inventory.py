"""Read-only views over the equipment identities registered for review."""

from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class Location:
    snapshot: str
    label: str
    slot: str
    role: str
    model: str
    name: str
    firmware: str
    serial: int
    options: tuple[tuple[str, str], ...]

    def record(self):
        return {
            "snapshot": self.snapshot, "label": self.label, "slot": self.slot,
            "role": self.role, "model": self.model, "name": self.name,
            "firmware": self.firmware, "serial": self.serial, "options": dict(self.options),
        }


def locations(catalog, *, snapshot=None, role=None, model=None, query=""):
    words = query.casefold().split()
    rows = []
    for registered in catalog.list():
        if snapshot and registered["id"] != snapshot:
            continue
        for component in registered["components"]:
            if role and component["role"] != role or model and component["model"] != model:
                continue
            opts = tuple(sorted(component["options"].items()))
            row = Location(registered["id"], registered["label"], component["slot"], component["role"],
                           component["model"], component["name"], component["firmware"], component["serial"], opts)
            searchable = " ".join((row.snapshot, row.label, row.slot, row.role, row.model, row.name,
                                   row.firmware, str(row.serial), *(f"{key}={value}" for key, value in opts))).casefold()
            if all(word in searchable for word in words):
                rows.append(row)
    return tuple(sorted(rows, key=lambda row: (row.snapshot, row.role != "host", row.slot)))


def inventory_summary(rows):
    models = Counter(row.model for row in rows)
    firmware = Counter((row.model, row.firmware) for row in rows)
    roles = Counter(row.role for row in rows)
    indexed = {(row.model, row.serial) for row in rows}
    return {
        "snapshots": len({row.snapshot for row in rows}), "physical_identities": len(indexed),
        "locations": len(rows), "models": dict(sorted(models.items())),
        "firmware": [{"model": model, "firmware": release, "count": count}
                     for (model, release), count in sorted(firmware.items())],
        "roles": dict(sorted(roles.items())),
    }


def observations(catalog, model, serial):
    # Locations are observations from the supplied snapshot catalog; no installation
    # chronology is inferred from their names or from the order in the file.
    return tuple(row for row in locations(catalog, model=model) if row.serial == serial)

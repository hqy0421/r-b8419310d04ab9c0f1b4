"""Reveal which registered identities can use entries from a chosen edition."""

from collections import Counter
from dataclasses import dataclass

from ..assets.inventory import locations
from ..evidence import match
from .library import search


@dataclass(frozen=True)
class EditionCoverage:
    snapshot: str
    slot: str
    model: str
    serial: int
    firmware: str
    matched: tuple[str, ...]
    withheld: tuple[tuple[str, str], ...]
    excluded: tuple[tuple[str, str], ...]


def inspect_edition(snapshots, manuals, publication, edition, *, snapshot=None, operation=None,
                    model=None, include_unrelated=False):
    available = search(manuals, publication=publication, edition=edition, operation=operation)
    by_role = {role: [source for source in available if source.scope.role == role]
               for role in {source.scope.role for source in available}}
    found = []
    for entry in locations(snapshots, snapshot=snapshot, model=model):
        candidates = by_role.get(entry.role, [])
        if not include_unrelated:
            candidates = [item for item in candidates if item.scope.model == entry.model]
        if not candidates:
            continue
        current = snapshots.get(entry.snapshot)
        asset = next(item for item in current.components if item.slot == entry.slot)
        matched, uncertain, excluded = [], [], []
        for source in candidates:
            status, reasons = match(asset, source.scope)
            if status == "applicable":
                matched.append(source.id)
            elif status == "undetermined":
                uncertain.append((source.id, ", ".join(reasons)))
            else:
                excluded.append((source.id, ", ".join(reasons)))
        found.append(EditionCoverage(entry.snapshot, entry.slot, entry.model, entry.serial, entry.firmware,
                                     tuple(matched), tuple(uncertain), tuple(excluded)))
    return tuple(found)


def coverage_totals(rows):
    codes = Counter(reason for row in rows for _, reason in (*row.withheld, *row.excluded))
    return {
        "positions": len(rows), "with_source": sum(bool(row.matched) for row in rows),
        "unconfirmed": sum(bool(row.withheld) for row in rows),
        "uncovered": sum(not row.matched and not row.withheld for row in rows),
        "matched": sum(len(row.matched) for row in rows), "reason_counts": dict(codes),
    }

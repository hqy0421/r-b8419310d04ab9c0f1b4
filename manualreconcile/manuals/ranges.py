"""Summarise the declared applicability bands of an edition."""

from collections import defaultdict
from dataclasses import dataclass

from .library import render_version, search


@dataclass(frozen=True)
class Band:
    role: str
    model: str
    firmware: str
    serials: str
    conditions: tuple[tuple[str, str], ...]
    source_ids: tuple[str, ...]


def applicability_bands(catalog, publication, edition, operation=None):
    grouped = defaultdict(list)
    for item in search(catalog, publication=publication, edition=edition, operation=operation):
        scope = item.scope
        key = (scope.role, scope.model, scope.min_firmware, scope.max_firmware,
               scope.min_serial, scope.max_serial, tuple(sorted(scope.options.items())))
        grouped[key].append(item.id)
    rows = []
    for (role, model, min_fw, max_fw, min_serial, max_serial, opts), sources in sorted(grouped.items()):
        fw = f"{render_version(min_fw)} – {render_version(max_fw)}"
        serials = f"{min_serial} – {max_serial}"
        rows.append(Band(role, model, fw, serials, opts, tuple(sources)))
    return tuple(rows)

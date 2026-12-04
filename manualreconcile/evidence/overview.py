"""Summarise evidence by component and preserve reasons for each category."""

from collections import Counter
from dataclasses import dataclass

from . import collect


@dataclass(frozen=True)
class EvidenceRow:
    snapshot: str
    operation: str
    slot: str
    source_id: str
    status: str
    publication: str
    edition: str
    page: int
    group: str
    action: str
    quote: str
    reasons: tuple[str, ...]


def overview(snapshot, operation, catalog, *, slot=None, status=None, text=""):
    selected = []
    words = text.casefold().split()
    for unit in collect(snapshot, operation, catalog):
        if slot and unit.slot != slot:
            continue
        for item in unit.findings:
            if status and item.status != status:
                continue
            passage = item.passage
            haystack = " ".join((passage.id, passage.publication, passage.edition, passage.text, passage.group,
                                 passage.action, *item.reasons)).casefold()
            if not all(word in haystack for word in words):
                continue
            selected.append(EvidenceRow(snapshot.id, operation, unit.slot, passage.id, item.status,
                                        passage.publication, passage.edition, passage.page, passage.group,
                                        passage.action, passage.text, item.reasons))
    return tuple(selected)


def reason_counts(rows):
    counts = Counter((row.slot, row.status, reason) for row in rows
                     for reason in (row.reasons or ("evidence_available",)))
    return tuple((slot, status, reason, count) for (slot, status, reason), count in sorted(counts.items()))


def filter_components(snapshot, operation, catalog):
    units = collect(snapshot, operation, catalog)
    details = {row.slot: row for row in snapshot.components}
    result = []
    for unit in units:
        status = Counter(row.status for row in unit.findings)
        asset = details[unit.slot]
        result.append({
            "slot": asset.slot, "model": asset.model, "firmware": asset.firmware, "serial": asset.serial,
            "counts": {key: status[key] for key in ("applicable", "undetermined", "excluded", "superseded")},
        })
    return result

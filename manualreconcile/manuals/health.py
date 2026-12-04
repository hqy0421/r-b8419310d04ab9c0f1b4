"""Describe catalog coverage and structural concerns independent of applicability."""

from collections import defaultdict
from dataclasses import dataclass

from .library import passages


@dataclass(frozen=True)
class HealthFinding:
    code: str
    publication: str
    edition: str
    operation: str
    scope: str
    ids: tuple[str, ...]
    detail: str


def inspect_catalog(catalog):
    groups = defaultdict(list)
    identical = defaultdict(list)
    for passage in passages(catalog):
        key = (passage.publication, passage.edition, passage.operation, passage.scope.role, passage.scope.model)
        groups[key].append(passage)
        text = " ".join(passage.text.casefold().split())
        identical[(passage.publication, passage.edition, text)].append(passage)
    rows = []
    for (pub, edition, operation, role, model), items in groups.items():
        repaired = [item for item in items if item.supersedes]
        if repaired:
            rows.append(HealthFinding(
                "Correction references", pub, edition, operation, f"{role} {model}",
                tuple(item.id for item in repaired), f"{len(repaired)} passage(s) explicitly replace another passage.",
            ))
        for candidate in items:
            if not candidate.text.strip():
                rows.append(HealthFinding("Blank quotation", pub, edition, operation, f"{role} {model}",
                                          (candidate.id,), "No quotation text is available."))
    for (pub, edition, _), items in identical.items():
        if len({(item.group, item.action) for item in items}) > 1:
            rows.append(HealthFinding("Repeated wording", pub, edition, ", ".join(sorted({row.operation for row in items})),
                                      ", ".join(sorted({row.scope.model for row in items})),
                                      tuple(item.id for item in items), "The same text appears under distinct action labels."))
    return tuple(sorted(rows, key=lambda row: (row.publication, row.edition, row.code, row.operation)))

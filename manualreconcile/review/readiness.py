"""Survey work that can be independently reviewed for registered equipment."""

from collections import Counter
from dataclasses import dataclass

from . import LocalProposer, review


@dataclass(frozen=True)
class Readiness:
    snapshot: str
    operation: str
    status: str
    slots: int
    supported: int
    citations: int
    reasons: tuple[str, ...]


def report(snapshots, catalog, *, snapshot=None, operation=None, state=None):
    selected = [snapshots.get(snapshot)] if snapshot else [snapshots.get(item["id"]) for item in snapshots.list()]
    operations = [operation] if operation else catalog.operations()
    if operation and operation not in catalog.operations():
        raise KeyError(operation)
    proposer = LocalProposer()
    result = []
    for equipment in selected:
        for action in operations:
            row = review(equipment, action, catalog, proposer)
            if state and row["status"] != state:
                continue
            counts = Counter(unit["status"] for unit in row["units"])
            citations = sum(len(unit["citations"]) for unit in row["units"])
            reasons = set(row["reasons"])
            for unit in row["units"]:
                reasons.update(unit["reasons"])
            result.append(Readiness(equipment.id, action, row["status"], len(row["units"]),
                                    counts["supported"], citations, tuple(sorted(reasons))))
    return tuple(result)


def totals(rows):
    return {"checks": len(rows), "supported": sum(row.status == "supported" for row in rows),
            "unresolved": sum(row.status == "needs_review" for row in rows),
            "citations": sum(row.citations for row in rows)}


def blockers(rows):
    counts = Counter(reason for row in rows for reason in row.reasons)
    return tuple(sorted(counts.items(), key=lambda item: (-item[1], item[0])))

"""Build a review and verify every suggested source against eligible evidence."""

from typing import Protocol

from ..assets import Snapshot
from ..evidence import collect
from ..manuals import ManualCatalog


class Proposer(Protocol):
    def propose(self, slot: str, operation: str, eligible: tuple[dict, ...]) -> list[dict]:
        """Return candidate source citations for this unit."""


class LocalProposer:
    def propose(self, slot: str, operation: str, eligible: tuple[dict, ...]) -> list[dict]:
        return [dict(item) for item in eligible]


def review(snapshot: Snapshot, operation: str, manuals: ManualCatalog, proposer: Proposer) -> dict:
    units = []
    for unit in collect(snapshot, operation, manuals):
        applicable = [item.passage for item in unit.findings if item.status == "applicable"]
        reasons = []
        if not applicable:
            reasons.append("no_applicable_evidence")
        if any(item.status == "undetermined" for item in unit.findings):
            reasons.append("conditions_unconfirmed")
        groups: dict[str, set[str]] = {}
        for item in applicable:
            groups.setdefault(item.group, set()).add(item.action)
        reasons.extend(f"mutually_exclusive:{group}" for group, actions in sorted(groups.items())
                       if len(actions) > 1)
        verified = []
        if not reasons:
            allowed = {item.id: item.citation() for item in applicable}
            candidates = proposer.propose(unit.slot, operation, tuple(dict(item) for item in allowed.values()))
            supplied = {}
            if isinstance(candidates, list):
                for candidate in candidates:
                    ident = candidate.get("id") if isinstance(candidate, dict) else None
                    if (not isinstance(ident, str) or ident not in allowed
                            or candidate != allowed[ident]
                            or any(type(value) is not type(allowed[ident][key])
                                   for key, value in candidate.items())):
                        reasons.append("invalid_suggested_citation")
                        break
                    supplied[ident] = candidate
                if set(supplied) != set(allowed) and not reasons:
                    reasons.append("incomplete_suggested_citations")
            else:
                reasons.append("invalid_suggestion")
            if not reasons:
                verified = [allowed[ident] for ident in sorted(allowed)]
        units.append({"slot": unit.slot, "status": "supported" if not reasons else "needs_review",
                      "reasons": reasons, "citations": verified})
    status = "supported" if units and all(unit["status"] == "supported" for unit in units) else "needs_review"
    return {"snapshot": snapshot.id, "operation": operation, "status": status, "units": units,
            "reasons": ["no_target_components"] if not units else []}

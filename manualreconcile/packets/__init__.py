"""Create and independently validate a portable maintenance packet."""

import hashlib
import json

from ..assets import Snapshot, SnapshotCatalog
from ..manuals import ManualCatalog
from ..review import LocalProposer, Proposer, review


def digest(payload: dict) -> str:
    data = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def make(snapshot: Snapshot, operation: str, manuals: ManualCatalog, proposer: Proposer) -> dict:
    outcome = review(snapshot, operation, manuals, proposer)
    if outcome["status"] != "supported":
        raise PacketBlocked(outcome)
    payload = {"format": 1, "snapshot": snapshot.describe(), "review": outcome}
    return {"payload": payload, "sha256": digest(payload)}


class PacketBlocked(ValueError):
    def __init__(self, outcome: dict):
        super().__init__("review is required before export")
        self.outcome = outcome


def verify(packet: dict, snapshots: SnapshotCatalog, manuals: ManualCatalog) -> dict:
    try:
        payload = packet["payload"]
        if not isinstance(payload, dict) or type(payload["format"]) is not int or payload["format"] != 1:
            return {"valid": False, "reason": "unsupported_format"}
        if packet["sha256"] != digest(payload):
            return {"valid": False, "reason": "digest_mismatch"}
        snapshot = snapshots.get(payload["snapshot"]["id"])
        if digest(snapshot.describe()) != digest(payload["snapshot"]):
            return {"valid": False, "reason": "snapshot_mismatch"}
        proposed = payload["review"]
        for unit in proposed["units"]:
            for citation in unit["citations"]:
                if digest(manuals.locate(citation["id"]).citation()) != digest(citation):
                    return {"valid": False, "reason": "citation_mismatch"}
        current = review(snapshot, proposed["operation"], manuals, LocalProposer())
        if current["status"] != "supported" or digest(current) != digest(proposed):
            return {"valid": False, "reason": "review_mismatch"}
    except (AttributeError, KeyError, TypeError, ValueError):
        return {"valid": False, "reason": "invalid_or_unknown_reference"}
    return {"valid": True}

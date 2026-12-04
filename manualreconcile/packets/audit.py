"""Check downloaded packet files using the same read-only verification as the service."""

from dataclasses import dataclass
import json
from pathlib import Path

from . import verify


MAX_PACKET = 12 * 1024**2


@dataclass(frozen=True)
class PacketFile:
    target: Path
    valid: bool
    reason: str
    snapshot: str
    operation: str
    digest: str
    citations: int
    notes: tuple[str, ...]


def inspect_packet(path, snapshots, manuals):
    target = Path(path)
    try:
        with target.open("rb") as stream:
            raw = stream.read(MAX_PACKET + 1)
        if len(raw) > MAX_PACKET:
            return PacketFile(target, False, "packet_too_large", "", "", "", 0, ())
        packet = json.loads(raw)
    except OSError as error:
        return PacketFile(target, False, "read_error", "", "", "", 0, (str(error),))
    except (ValueError, UnicodeError) as error:
        return PacketFile(target, False, "invalid_json", "", "", "", 0, (str(error),))
    result = verify(packet, snapshots, manuals)
    if not result["valid"]:
        return PacketFile(target, False, result["reason"], "", "", "", 0, ())
    report = packet["payload"]["review"]
    notes = tuple(
        f"{unit['slot']}: {source['publication']} {source['edition']} page {source['page']} ({source['id']})"
        for unit in report["units"] for source in unit["citations"]
    )
    return PacketFile(target, True, "verified", report["snapshot"], report["operation"],
                      packet["sha256"], len(notes), notes)


def audit_directory(path, snapshots, manuals):
    root = Path(path)
    if not root.is_dir():
        raise ValueError("Choose an existing directory of packet JSON files.")
    files = sorted(root.glob("*.json"), key=lambda target: target.name.casefold())
    if len(files) > 500:
        raise ValueError("Select a directory with at most 500 files for one check.")
    return tuple(inspect_packet(item, snapshots, manuals) for item in files)


def audit_summary(results):
    count = sum(item.valid for item in results)
    reused = {}
    for item in results:
        if item.valid:
            reused.setdefault(item.digest, []).append(item.target.name)
    copies = {checksum: tuple(names) for checksum, names in reused.items() if len(names) > 1}
    return {"checked": len(results), "verified": count, "failed": len(results) - count, "duplicates": copies}

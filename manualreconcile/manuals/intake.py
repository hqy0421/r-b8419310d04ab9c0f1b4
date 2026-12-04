"""Inspect candidate manual catalog files before they are used for a review."""

from dataclasses import dataclass
import json
from pathlib import Path

from ..assets import firmware


LIMIT = 25 * 1024**2


@dataclass(frozen=True)
class Finding:
    kind: str
    level: str
    row: int
    identifier: str
    field: str
    message: str


@dataclass(frozen=True)
class Intake:
    file: Path
    entries: int
    findings: tuple[Finding, ...]

    @property
    def valid(self):
        return not any(item.level == "Error" for item in self.findings)


def read_candidate(path):
    with Path(path).open("rb") as stream:
        buffer = stream.read(LIMIT + 1)
    if len(buffer) > LIMIT:
        raise ValueError("Catalog files larger than 25 MiB are not supported.")
    return json.loads(buffer)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def whole(value):
    return type(value) is int


def inspect_scope(raw, emit):
    if not isinstance(raw, dict):
        emit("Error", "scope", "Supply model, role, firmware bounds, serial bounds and the recorded option requirements.")
        return
    for name in ("model", "role"):
        if not nonempty(raw.get(name)):
            emit("Error", f"scope.{name}", "An exact non-empty value is required.")
    bounds = {}
    for key in ("min_firmware", "max_firmware"):
        try:
            bounds[key] = firmware(raw.get(key))
        except (ValueError, TypeError):
            emit("Error", f"scope.{key}", "Use three numeric parts.")
    if len(bounds) == 2 and bounds["min_firmware"] > bounds["max_firmware"]:
        emit("Error", "scope.min_firmware", "Minimum firmware is after the maximum firmware.")
    for key in ("min_serial", "max_serial"):
        if not whole(raw.get(key)) or raw[key] < 0:
            emit("Error", f"scope.{key}", "Use a non-negative integer.")
    if whole(raw.get("min_serial")) and whole(raw.get("max_serial")) and raw["min_serial"] > raw["max_serial"]:
        emit("Error", "scope.min_serial", "Minimum serial is greater than the maximum serial.")
    facts = raw.get("options", {})
    if not isinstance(facts, dict):
        emit("Error", "scope.options", "Use an object keyed by the required option names.")
    elif not all(nonempty(key) and nonempty(value) for key, value in facts.items()):
        emit("Error", "scope.options", "Option names and required values must be non-empty text.")


def identify(row):
    identifier = row.get("id")
    return identifier if nonempty(identifier) else ""


def key_location(row):
    fields = ("publication", "edition", "page", "section", "paragraph")
    if all(nonempty(row.get(key)) for key in ("publication", "edition", "section")) and (
        whole(row.get("page")) and whole(row.get("paragraph"))
    ):
        return tuple(row[name] for name in fields)
    return None


def family(row):
    scope = row.get("scope")
    if not isinstance(scope, dict):
        return None
    return scope.get("model"), scope.get("role"), row.get("operation"), row.get("group")


def inspect_rows(path, rows):
    findings = []
    if not isinstance(rows, list):
        return Intake(path, 0, (Finding("Document", "Error", 0, "", "root", "Use an array of manual passages."),))
    if not rows:
        findings.append(Finding("Document", "Warning", 0, "", "root", "A catalog with no passages cannot support a review."))
    identifiers, addresses = {}, {}
    links = []
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            findings.append(Finding("Record", "Error", index, "", "record", "Use an object for each passage."))
            continue
        current = identify(row)

        def emit(level, field, message):
            findings.append(Finding("Record", level, index, current, field, message))

        expected = {"id", "publication", "edition", "section", "text", "operation", "action", "group",
                    "paragraph", "page", "scope", "supersedes"}
        for key in sorted(row.keys() - expected):
            emit("Error", key, "Remove this field; it is outside the catalog schema.")
        for key in ("id", "publication", "edition", "section", "text", "operation", "action", "group"):
            if not nonempty(row.get(key)):
                emit("Error", key, "Use a non-empty text value.")
        for key in ("page", "paragraph"):
            if not whole(row.get(key)) or row[key] < 0:
                emit("Error", key, "Use a non-negative integer.")
        inspect_scope(row.get("scope"), emit)
        if current in identifiers:
            emit("Error", "id", f"Already used on row {identifiers[current][0]}.")
        elif current:
            identifiers[current] = (index, row)
        coord = key_location(row)
        if coord in addresses:
            emit("Error", "location", f"Publication location already occurs on row {addresses[coord]}.")
        elif coord is not None:
            addresses[coord] = index
        replaces = row.get("supersedes", [])
        if not isinstance(replaces, list) or not all(nonempty(ident) for ident in replaces):
            emit("Error", "supersedes", "Use an array of passage IDs.")
        else:
            if len(set(replaces)) != len(replaces):
                emit("Warning", "supersedes", "The same correction target appears more than once.")
            links.extend((index, current, row, target) for target in set(replaces))
    for index, current, source, target in sorted(links, key=lambda item: (item[0], item[3])):
        if current == target or target not in identifiers:
            message = f"Correction target {target} is unavailable or refers to itself."
        else:
            _, old = identifiers[target]
            if family(source) != family(old) or old.get("supersedes"):
                message = f"Correction target {target} has different applicability or already corrects a source."
            else:
                continue
        findings.append(Finding("Reference", "Error", index, current, "supersedes", message))
    return Intake(path, len(rows), tuple(sorted(findings, key=lambda item: (item.row, item.kind, item.field, item.message))))


def check(path):
    path = Path(path)
    try:
        rows = read_candidate(path)
    except (OSError, UnicodeError, ValueError) as error:
        return Intake(path, 0, (Finding("Document", "Error", 0, "", "file", str(error)),))
    return inspect_rows(path, rows)

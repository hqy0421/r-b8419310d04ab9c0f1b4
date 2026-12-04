"""Match source passages to individual physical components."""

from dataclasses import dataclass, replace

from ..assets import Component, Snapshot, firmware
from ..manuals import Applicability, ManualCatalog, Passage


@dataclass(frozen=True)
class Finding:
    passage: Passage
    status: str
    reasons: tuple[str, ...]

    def describe(self) -> dict:
        return {"status": self.status, "reasons": list(self.reasons),
                "group": self.passage.group, "action": self.passage.action,
                "citation": self.passage.citation()}


@dataclass(frozen=True)
class UnitEvidence:
    slot: str
    findings: tuple[Finding, ...]

    def describe(self) -> dict:
        return {"slot": self.slot, "findings": [item.describe() for item in self.findings]}


def match(component: Component, scope: Applicability) -> tuple[str, tuple[str, ...]]:
    reasons = []
    if component.model != scope.model:
        reasons.append("model_mismatch")
    if component.role != scope.role:
        reasons.append("role_mismatch")
    if not scope.min_firmware <= firmware(component.firmware) <= scope.max_firmware:
        reasons.append("firmware_outside_range")
    if not scope.min_serial <= component.serial <= scope.max_serial:
        reasons.append("serial_outside_range")
    unknown = []
    for name, value in sorted(scope.options.items()):
        if name not in component.options:
            unknown.append(f"unknown_option:{name}")
        elif component.options[name] != value:
            reasons.append(f"option_mismatch:{name}")
    if reasons:
        return "excluded", tuple(reasons)
    return ("undetermined", tuple(unknown)) if unknown else ("applicable", ())


def collect(snapshot: Snapshot, operation: str, manuals: ManualCatalog) -> tuple[UnitEvidence, ...]:
    passages = manuals.for_operation(operation)
    units = []
    for component in snapshot.components:
        # A host-only procedure does not create a missing-evidence review for every module.
        candidates = [item for item in passages if item.scope.role == component.role]
        if not candidates:
            continue
        findings = [Finding(item, *match(component, item.scope)) for item in candidates]
        matches = {row.passage.id: row for row in findings}
        replacements: dict[str, list[str]] = {}
        for row in findings:
            if row.status != "applicable":
                continue
            for target_id in row.passage.supersedes:
                if matches[target_id].status == "applicable":
                    replacements.setdefault(target_id, []).append(row.passage.id)
        resolved = tuple(
            replace(row, status="superseded",
                    reasons=tuple(f"corrected_by:{item}" for item in sorted(replacements[row.passage.id])))
            if row.passage.id in replacements else row
            for row in findings
        )
        units.append(UnitEvidence(component.slot, resolved))
    return tuple(units)

"""Preview how a hypothetical equipment fact would change a review."""

from dataclasses import dataclass, replace
from types import MappingProxyType

from ..assets import firmware
from ..evidence.overview import overview
from . import LocalProposer, review


@dataclass(frozen=True)
class Difference:
    slot: str
    source: str
    previous: str
    trial: str
    previous_reasons: tuple[str, ...]
    trial_reasons: tuple[str, ...]
    text: str


@dataclass(frozen=True)
class Scenario:
    snapshot: str
    operation: str
    slot: str
    previous: dict
    changed: dict
    before_review: dict
    after_review: dict
    differences: tuple[Difference, ...]


def find_slot(snapshot, slot):
    for component in snapshot.components:
        if component.slot == slot:
            return component
    raise ValueError("Choose a component in the selected snapshot.")


def with_inputs(component, *, version=None, serial=None, key=None, value=None, drop=False):
    changes = {}
    if version is not None:
        firmware(version)
        changes["firmware"] = version
    if serial is not None:
        if type(serial) is not int or not 0 <= serial <= 2**53 - 1:
            raise ValueError("Enter a non-negative serial number.")
        changes["serial"] = serial
    if key:
        if not isinstance(key, str) or not key.strip() or len(key) > 80:
            raise ValueError("Enter an option key up to 80 characters.")
        options = dict(component.options)
        if drop:
            if key not in options:
                raise ValueError("This option was not recorded in the selected slot.")
            options.pop(key)
        else:
            if not isinstance(value, str) or not value.strip() or len(value) > 100:
                raise ValueError("Enter the option value for this trial.")
            options[key] = value.strip()
        changes["options"] = MappingProxyType(options)
    elif drop:
        raise ValueError("Choose the option to treat as unknown.")
    if not changes:
        raise ValueError("Enter a hypothetical firmware, serial, or option value.")
    return replace(component, **changes)


def differences(before, after):
    left = {(row.slot, row.source_id): row for row in before}
    right = {(row.slot, row.source_id): row for row in after}
    rows = []
    for slot, identifier in sorted(left.keys() | right.keys()):
        source = left.get((slot, identifier))
        updated = right.get((slot, identifier))
        if source == updated:
            continue
        rows.append(Difference(slot, identifier, source.status if source else "absent",
                               updated.status if updated else "absent",
                               source.reasons if source else (), updated.reasons if updated else (),
                               (updated or source).quote))
    return tuple(rows)


def preview(snapshot, operation, manuals, slot, **inputs):
    if operation not in manuals.operations():
        raise ValueError("Choose an operation in the active catalog.")
    base = find_slot(snapshot, slot)
    modified = with_inputs(base, **inputs)
    private_case = replace(snapshot, components=tuple(modified if item.slot == slot else item
                                                      for item in snapshot.components))
    proposer = LocalProposer()
    first = review(snapshot, operation, manuals, proposer)
    second = review(private_case, operation, manuals, proposer)
    change = differences(overview(snapshot, operation, manuals), overview(private_case, operation, manuals))
    return Scenario(snapshot.id, operation, slot, base.describe(), modified.describe(), first, second, change)


def summary(value):
    before = {unit["slot"]: unit for unit in value.before_review["units"]}
    after = {unit["slot"]: unit for unit in value.after_review["units"]}
    return tuple({
        "slot": slot, "before": before.get(slot, {}).get("status", "absent"),
        "after": after.get(slot, {}).get("status", "absent"),
        "before_citations": len(before.get(slot, {}).get("citations", ())),
        "after_citations": len(after.get(slot, {}).get("citations", ())),
        "reasons_before": before.get(slot, {}).get("reasons", []),
        "reasons_after": after.get(slot, {}).get("reasons", []),
    } for slot in sorted(before.keys() | after.keys()))

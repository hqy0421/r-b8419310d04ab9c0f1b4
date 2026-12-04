"""Explain recorded options and missing facts across equipment locations."""

from collections import Counter
from dataclasses import dataclass

from .inventory import locations


@dataclass(frozen=True)
class OptionPresence:
    snapshot: str
    slot: str
    model: str
    key: str
    state: str
    value: str


def relevant_keys(manuals, model, role):
    return {key for operation in manuals.operations() for passage in manuals.for_operation(operation)
            if passage.scope.model == model and passage.scope.role == role for key in passage.scope.options}


def option_report(catalog, manuals, *, snapshot=None, model=None, key=None, missing_only=False):
    rows = []
    for item in locations(catalog, snapshot=snapshot, model=model):
        recorded = dict(item.options)
        requested = relevant_keys(manuals, item.model, item.role)
        for name in sorted(requested | recorded.keys()):
            if key and name != key:
                continue
            if name in recorded:
                state = "Recorded" if name in requested else "Recorded, unused by catalog"
            else:
                state = "Needed by catalog, unknown"
            if missing_only and name in recorded:
                continue
            rows.append(OptionPresence(item.snapshot, item.slot, item.model, name, state, recorded.get(name, "")))
    return tuple(rows)


def options_summary(rows):
    missing = [row for row in rows if row.state == "Needed by catalog, unknown"]
    keys = Counter(row.key for row in missing)
    models = Counter(row.model for row in missing)
    return {
        "rows": len(rows), "unknowns": len(missing),
        "missing_keys": dict(sorted(keys.items())), "missing_models": dict(sorted(models.items())),
    }

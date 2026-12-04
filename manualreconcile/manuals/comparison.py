"""Compare the catalog records in two fixture directories by exact passage ID."""

from collections import Counter
from dataclasses import dataclass

from . import ManualCatalog
from .library import passages, render_version


@dataclass(frozen=True)
class CatalogChange:
    identifier: str
    status: str
    previous: object
    current: object
    fields: tuple[str, ...]

    @property
    def operation(self):
        return (self.current or self.previous).operation

    @property
    def model(self):
        return (self.current or self.previous).scope.model


def edition_location(item):
    return f"{item.publication} / {item.edition} / {item.section} / p.{item.page} / ¶{item.paragraph}"


def scope_text(item):
    scope = item.scope
    options = [f"{key}={value}" for key, value in sorted(scope.options.items())]
    return ", ".join((f"{scope.role} {scope.model}",
                     f"firmware {render_version(scope.min_firmware)} to {render_version(scope.max_firmware)}",
                     f"serial {scope.min_serial} to {scope.max_serial}", *options))


def compare(previous, current):
    before = {item.id: item for item in passages(previous)}
    after = {item.id: item for item in passages(current)}
    results = []
    for identifier in before.keys() | after.keys():
        left = before.get(identifier)
        right = after.get(identifier)
        if left is None:
            results.append(CatalogChange(identifier, "Added", None, right, ()))
        elif right is None:
            results.append(CatalogChange(identifier, "Removed", left, None, ()))
        elif left != right:
            checks = ("publication", "edition", "page", "section", "paragraph", "text", "operation",
                      "action", "group", "scope", "supersedes")
            fields = tuple(field for field in checks if getattr(left, field) != getattr(right, field))
            results.append(CatalogChange(identifier, "Changed", left, right, fields))
    return tuple(sorted(results, key=lambda row: (row.operation, row.model, row.status, row.identifier)))


def candidate_file(path, maximum=25 * 1024**2):
    if not path.is_file():
        raise ValueError("Choose a manual catalog JSON file.")
    if path.stat().st_size > maximum:
        raise ValueError("Choose a manual catalog no larger than 25 MiB.")
    return ManualCatalog.load(path)


def filter_changes(changes, *, operation=None, state=None, text=""):
    words = text.casefold().split()
    selected = []
    for row in changes:
        if operation and row.operation != operation or state and row.status != state:
            continue
        descriptions = [row.identifier, row.operation, row.model, *row.fields]
        descriptions.extend(edition_location(item) + " " + item.text
                            for item in (row.previous, row.current) if item is not None)
        haystack = " ".join(descriptions).casefold()
        if all(word in haystack for word in words):
            selected.append(row)
    return tuple(selected)


def change_counts(changes):
    status = Counter(item.status for item in changes)
    fields = Counter(field for item in changes for field in item.fields)
    return dict(status), dict(sorted(fields.items()))


def change_details(row):
    output = [f"{row.identifier} · {row.status}"]
    for title, record in (("Active catalog", row.previous), ("Candidate catalog", row.current)):
        if record is None:
            output.extend(("", f"{title} · No record"))
            continue
        output.extend(("", f"{title} · {edition_location(record)}", scope_text(record),
                       f"Operation {record.operation}, action {record.action}, group {record.group}",
                       f"Corrects {', '.join(record.supersedes) or 'no passages'}", record.text))
    return "\n".join(output)

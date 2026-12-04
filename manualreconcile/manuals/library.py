"""Browse source editions and exactly located passages."""

from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class EditionEntry:
    publication: str
    edition: str
    count: int
    operations: tuple[str, ...]
    roles: tuple[str, ...]
    models: tuple[str, ...]
    pages: tuple[int, ...]


def passages(catalog):
    return tuple(passage for op in catalog.operations() for passage in catalog.for_operation(op))


def editions(catalog):
    grouped = {}
    for item in passages(catalog):
        grouped.setdefault((item.publication, item.edition), []).append(item)
    return tuple(EditionEntry(
        publication, edition, len(matches), tuple(sorted({item.operation for item in matches})),
        tuple(sorted({item.scope.role for item in matches})), tuple(sorted({item.scope.model for item in matches})),
        tuple(sorted({item.page for item in matches})),
    ) for (publication, edition), matches in sorted(grouped.items()))


def search(catalog, *, query="", publication=None, edition=None, operation=None, model=None, corrections=False):
    words = query.casefold().split()
    matches = []
    candidates = catalog.for_operation(operation) if operation else passages(catalog)
    for source in candidates:
        if publication and source.publication != publication or edition and source.edition != edition:
            continue
        if model and source.scope.model != model:
            continue
        if corrections and not source.supersedes:
            continue
        all_text = " ".join((source.id, source.text, source.publication, source.edition, source.section,
                             source.operation, source.action, source.group, source.scope.model, str(source.page))).casefold()
        if all(word in all_text for word in words):
            matches.append(source)
    return tuple(sorted(matches, key=lambda item: (item.publication, item.edition, item.page,
                                                   item.section, item.paragraph, item.id)))


def render_version(parts):
    return ".".join(map(str, parts))


def describe(catalog, item):
    scope = item.scope
    corrections = [row.citation() for row in passages(catalog) if item.id in row.supersedes]
    return {
        **item.citation(), "action": item.action, "group": item.group, "operation": item.operation,
        "scope": {
            "role": scope.role, "model": scope.model,
            "firmware_min": render_version(scope.min_firmware), "firmware_max": render_version(scope.max_firmware),
            "serial_min": scope.min_serial, "serial_max": scope.max_serial, "options": dict(scope.options),
        },
        "replaces": [catalog.locate(ident).citation() for ident in item.supersedes],
        "corrected_by": corrections,
    }


def count_actions(matches):
    return Counter((item.operation, item.group, item.action) for item in matches)

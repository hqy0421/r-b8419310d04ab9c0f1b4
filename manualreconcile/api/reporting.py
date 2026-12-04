"""Read-only catalog and evidence reports for local HTTP clients."""

from dataclasses import asdict
from urllib.parse import parse_qs

from ..assets.inventory import inventory_summary, locations
from ..assets.options import option_report, options_summary
from ..evidence.overview import overview, reason_counts
from ..manuals.coverage import coverage_totals, inspect_edition
from ..manuals.library import describe, search
from ..manuals.ranges import applicability_bands
from ..review.readiness import blockers, report, totals


ROUTES = frozenset(("/reports/inventory", "/reports/options", "/reports/operations",
                    "/reports/edition-coverage", "/reports/sources", "/reports/evidence", "/reports/requirements"))


def filters(query):
    options = parse_qs(query, keep_blank_values=True, max_num_fields=20)
    if any(len(values) != 1 for values in options.values()):
        raise ValueError("Specify each filter once.")
    return {key: values[0] for key, values in options.items() if values[0]}


def allowed(filters, fields):
    if filters.keys() - fields:
        raise ValueError("Unknown report filter.")
    return filters


def serve(path, query, snapshots, manuals):
    scope = filters(query)
    if path == "/reports/inventory":
        entries = locations(snapshots, **allowed(scope, {"snapshot", "role", "model", "query"}))
        return {"inventory": [row.record() for row in entries], "summary": inventory_summary(entries)}
    if path == "/reports/options":
        allowed(scope, {"snapshot", "model", "key", "missing_only"})
        value = scope.pop("missing_only", "false")
        if value not in {"true", "false"}:
            raise ValueError("missing_only must be true or false.")
        rows = option_report(snapshots, manuals, **scope, missing_only=value == "true")
        return {"options": [asdict(row) for row in rows], "summary": options_summary(rows)}
    if path == "/reports/operations":
        entries = report(snapshots, manuals, **allowed(scope, {"snapshot", "operation", "state"}))
        return {"operations": [asdict(row) for row in entries], "summary": totals(entries), "blockers": blockers(entries)}
    if path == "/reports/edition-coverage":
        allowed(scope, {"snapshot", "model", "operation", "publication", "edition"})
        if not scope.get("publication") or not scope.get("edition"):
            raise ValueError("Select a publication and edition.")
        rows = inspect_edition(snapshots, manuals, **scope)
        return {"coverage": [asdict(row) for row in rows], "summary": coverage_totals(rows)}
    if path == "/reports/requirements":
        allowed(scope, {"publication", "edition", "operation"})
        if "publication" not in scope or "edition" not in scope:
            raise ValueError("Select a publication and edition.")
        return {"requirements": [asdict(row) for row in applicability_bands(manuals, **scope)]}
    if path == "/reports/sources":
        allowed(scope, {"query", "publication", "edition", "operation", "model"})
        return {"sources": [describe(manuals, row) for row in search(manuals, **scope)]}
    if path == "/reports/evidence":
        allowed(scope, {"snapshot", "operation", "slot", "status", "text"})
        if "snapshot" not in scope or "operation" not in scope:
            raise ValueError("Select a registered snapshot and operation.")
        chosen = snapshots.get(scope.pop("snapshot"))
        operation = scope.pop("operation")
        if operation not in manuals.operations():
            raise KeyError(operation)
        rows = overview(chosen, operation, manuals, **scope)
        return {"findings": [asdict(row) for row in rows], "reasons": reason_counts(rows)}
    raise KeyError(path)

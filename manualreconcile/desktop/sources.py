"""Source and identity browsers for the local review workspace."""

from tkinter import ttk

from ..assets.inventory import inventory_summary, locations, observations
from ..assets.options import option_report, options_summary
from ..manuals.health import inspect_catalog
from ..manuals.library import describe, editions, search
from .widgets import banner, button, chooser, choice_value, Details, display_options, entry, explain, export_table, Grid, label, toolbar


class InventoryView:
    def __init__(self, parent, catalog):
        self.parent = parent
        self.catalog = catalog
        label(parent, "Equipment inventory", heading=True).pack(anchor="w", pady=(0, 8))
        controls = toolbar(parent)
        self.snapshot = chooser(controls, "Snapshot", ("All", *(row["id"] for row in catalog.list())),
                                changed=self.reload)
        models = tuple(sorted({row.model for row in locations(catalog)}))
        self.model = chooser(controls, "Model", ("All", *models), width=13, changed=self.reload)
        self.role = chooser(controls, "Role", ("All", "host", "module"), width=10, changed=self.reload)
        searching = toolbar(parent)
        self.filter, field = entry(searching, "Find equipment")
        field.bind("<Return>", lambda _: self.reload())
        button(searching, "Apply filters", self.reload)
        button(searching, "Export inventory…", self.export)
        self.status = banner(parent)
        self.table = Grid(parent, [("Snapshot", 155), ("Slot", 95), ("Role", 95), ("Model", 95), ("Name", 120),
                                   ("Firmware", 105), ("Serial", 120), ("Recorded options", 180)], select=self.select)
        self.info = Details(parent)
        self.reload()

    @staticmethod
    def cells(row):
        return (row.snapshot, row.slot, row.role, row.model, row.name, row.firmware,
                row.serial, display_options(dict(row.options)))

    def reload(self):
        rows = locations(self.catalog, snapshot=choice_value(self.snapshot), role=choice_value(self.role),
                         model=choice_value(self.model), query=self.filter.get())
        self.table.replace(rows, self.cells)
        summary = inventory_summary(rows)
        self.status.set(f"{summary['locations']} registered locations · {summary['snapshots']} snapshots · "
                        f"{summary['physical_identities']} model and serial pairs")

    def select(self, row):
        if row is None:
            self.info.show("Select a registered component to view its identities and other catalog occurrences.")
            return
        seen = observations(self.catalog, row.model, row.serial)
        label = explain([("Snapshot", row.label), ("Options", display_options(dict(row.options))),
                         ("Model and serial observations", len(seen))])
        locations_text = [f"{item.snapshot} / {item.slot} · firmware {item.firmware}" for item in seen]
        self.info.show("\n".join((label, *locations_text)))

    def export(self):
        cols = ("snapshot", "slot", "role", "model", "name", "firmware", "serial", "recorded_options")
        export_table(self.parent, self.status, "registered-equipment.csv", cols, map(self.cells, self.table.rows))


class OptionsView:
    def __init__(self, parent, snapshots, manuals):
        self.parent = parent
        self.snapshots = snapshots
        self.manuals = manuals
        label(parent, "Option evidence", heading=True).pack(anchor="w", pady=(0, 8))
        controls = toolbar(parent)
        self.snapshot = chooser(controls, "Snapshot", ("All", *(row["id"] for row in snapshots.list())),
                                changed=self.reload)
        known = tuple(sorted({row.key for row in option_report(snapshots, manuals)}))
        self.option = chooser(controls, "Option", ("All", *known), changed=self.reload)
        self.mode = chooser(controls, "Scope", ("All", "Unknown facts"), width=14, changed=self.reload)
        button(controls, "Export options…", self.export)
        self.status = banner(parent)
        self.table = Grid(parent, [("Snapshot", 165), ("Slot", 92), ("Model", 92), ("Option", 110),
                                   ("State", 200), ("Value", 140)], select=self.select)
        self.info = Details(parent, height=6)
        self.reload()

    @staticmethod
    def cells(row):
        return row.snapshot, row.slot, row.model, row.key, row.state, row.value

    def reload(self):
        rows = option_report(self.snapshots, self.manuals, snapshot=choice_value(self.snapshot),
                             key=choice_value(self.option), missing_only=self.mode.current() == 1)
        totals = options_summary(rows)
        self.status.set(f"{totals['rows']} location facts · {totals['unknowns']} values still unknown")
        self.table.replace(rows, self.cells)

    def select(self, row):
        if row is None:
            self.info.show("Select an option fact to inspect the manual passages that request it.")
            return
        sources = [p for p in search(self.manuals, model=row.model) if row.key in p.scope.options]
        detail = [
            f"{p.publication} {p.edition} · page {p.page} · {p.operation} requires {row.key}={p.scope.options[row.key]}"
            for p in sources
        ]
        self.info.show("\n".join([f"{row.snapshot} / {row.slot} · {row.state}", *detail]))

    def export(self):
        columns = ("snapshot", "slot", "model", "option", "state", "recorded_value")
        export_table(self.parent, self.status, "option-evidence.csv", columns, map(self.cells, self.table.rows))


class LibraryView:
    def __init__(self, parent, catalog):
        self.parent = parent
        self.catalog = catalog
        self.editions = editions(catalog)
        self.focused = None
        label(parent, "Manual library", heading=True).pack(anchor="w", pady=(0, 8))
        controls = toolbar(parent)
        self.publications = chooser(controls, "Publication", ("All", *sorted({row.publication for row in self.editions})),
                                    changed=self.select_publication)
        self.versions = chooser(controls, "Edition", ("All", *sorted({row.edition for row in self.editions})),
                                width=12, changed=self.reload)
        self.operations = chooser(controls, "Operation", ("All", *catalog.operations()), changed=self.reload)
        searching = toolbar(parent)
        self.filter, field = entry(searching, "Find text or ID")
        field.bind("<Return>", lambda _: self.reload())
        self.mode = chooser(searching, "Type", ("All", "Correction notices"), width=16, changed=self.reload)
        button(searching, "Apply filters", self.reload)
        button(searching, "Export citations…", self.export)
        self.status = banner(parent)
        self.table = Grid(parent, [("Publication", 145), ("Edition", 90), ("Page", 60), ("Section", 105),
                                   ("Passage ID", 160), ("Operation", 150), ("Action", 135)], select=self.show)
        self.description = Details(parent, height=10)
        self.reload()

    @staticmethod
    def cells(row):
        return row.publication, row.edition, row.page, row.section, row.id, row.operation, row.action

    def select_publication(self):
        name = choice_value(self.publications)
        options = ("All", *sorted({row.edition for row in self.editions if not name or row.publication == name}))
        self.versions.configure(values=options)
        self.versions.current(0)
        self.reload()

    def reload(self):
        matches = search(self.catalog, query=self.filter.get(), publication=choice_value(self.publications),
                         edition=choice_value(self.versions), operation=choice_value(self.operations),
                         corrections=self.mode.current() == 1)
        self.table.replace(matches, self.cells)
        self.status.set(f"{len(matches)} passages across {len({(item.publication, item.edition) for item in matches})} editions")

    def reveal(self, identifier):
        target = self.catalog.locate(identifier)
        self.publications.current(0)
        self.select_publication()
        self.operations.current(0)
        self.mode.current(0)
        self.filter.set(target.id)
        self.reload()
        for index, row in enumerate(self.table.rows):
            if row.id == identifier:
                self.table.tree.selection_set(str(index))
                self.table.tree.see(str(index))
                self.show(row)
                break

    def show(self, item):
        if item is None:
            self.description.show("Select a passage to read its full original text, source location and applicability.")
            return
        info = describe(self.catalog, item)
        scope = info["scope"]
        loc = explain([("Source", f"{item.publication} — {item.edition}"),
                       ("Location", f"page {item.page}, section {item.section}, paragraph {item.paragraph}"),
                       ("Action", f"{item.action} ({item.group})"), ("Source role and model", f"{scope['role']} {scope['model']}"),
                       ("Firmware", f"{scope['firmware_min']} to {scope['firmware_max']}"),
                       ("Serial", f"{scope['serial_min']} to {scope['serial_max']}"),
                       ("Required options", display_options(scope["options"])),
                       ("Replaces", ", ".join(row["id"] for row in info["replaces"]) or "None"),
                       ("Corrected by", ", ".join(row["id"] for row in info["corrected_by"]) or "None")])
        self.description.show(f"{loc}\n\n{item.text}")

    def export(self):
        cols = ("publication", "edition", "page", "section", "id", "operation", "action", "paragraph", "text")
        rows = ((*self.cells(item), item.paragraph, item.text) for item in self.table.rows)
        export_table(self.parent, self.status, "manual-citations.csv", cols, rows)


class HealthView:
    def __init__(self, parent, manuals, open_citation):
        self.parent = parent
        self.catalog = manuals
        self.open_citation = open_citation
        self.records = inspect_catalog(manuals)
        label(parent, "Catalog checks", heading=True).pack(anchor="w", pady=(0, 8))
        bar = toolbar(parent)
        self.kind = chooser(bar, "Finding", ("All", *sorted({row.code for row in self.records})), changed=self.reload)
        self.pub = chooser(bar, "Publication", ("All", *sorted({row.publication for row in self.records})), changed=self.reload)
        self.open_button = button(bar, "View first cited passage", self.open_first)
        button(bar, "Save catalog report…", self.export)
        self.status = banner(parent)
        self.table = Grid(parent, [("Finding", 184), ("Publication", 142), ("Edition", 82),
                                   ("Operation", 145), ("Scope", 114), ("Passages", 180)],
                          select=self.select, open_entry=self.open_item)
        self.detail = Details(parent, height=8)
        self.reload()

    @staticmethod
    def cells(row):
        return row.code, row.publication, row.edition, row.operation, row.scope, ", ".join(row.ids)

    def reload(self):
        kind, pub = choice_value(self.kind), choice_value(self.pub)
        found = [row for row in self.records if (not kind or row.code == kind) and (not pub or row.publication == pub)]
        self.table.replace(found, self.cells)
        self.status.set(f"{len(found)} catalog findings")

    def select(self, record):
        self.open_button.configure(state="normal" if record else "disabled")
        if not record:
            self.detail.show("Select a finding for the source passages and their original wording.")
            return
        original = [self.catalog.locate(identifier) for identifier in record.ids]
        self.detail.show("\n\n".join((record.detail, *(f"{item.id} · {item.text}" for item in original))))

    def open_item(self, row):
        if row and row.ids:
            self.open_citation(row.ids[0])

    def open_first(self):
        self.open_item(self.table.current())

    def export(self):
        fields = ("finding", "publication", "edition", "operation", "scope", "source_ids", "details")
        rows = ((*self.cells(row), row.detail) for row in self.table.rows)
        export_table(self.parent, self.status, "catalog-checks.csv", fields, rows)

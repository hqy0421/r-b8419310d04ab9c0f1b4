"""Compare imports and inspect a particular edition against registered equipment."""

from pathlib import Path
from tkinter import BooleanVar, filedialog, Toplevel, ttk

from ..manuals.comparison import candidate_file, change_counts, change_details, compare, filter_changes
from ..manuals.coverage import coverage_totals, inspect_edition
from ..manuals.library import editions
from ..manuals.ranges import applicability_bands
from .widgets import banner, button, chooser, choice_value, Details, entry, export_table, Grid, label, toolbar


class CatalogComparison:
    def __init__(self, parent, active):
        self.parent = parent
        self.active = active
        self.candidate = None
        self.rows = ()
        label(parent, "Candidate catalog comparison", heading=True).pack(anchor="w", pady=(0, 8))
        controls = toolbar(parent)
        button(controls, "Open candidate manuals.json…", self.open)
        self.operation = chooser(controls, "Operation", ("All", *active.operations()), changed=self.filter)
        self.state = chooser(controls, "Change", ("All", "Added", "Removed", "Changed"), changed=self.filter)
        search = toolbar(parent)
        self.find, entry_control = entry(search, "Find source")
        entry_control.bind("<Return>", lambda _: self.filter())
        button(search, "Apply filter", self.filter)
        button(search, "Export comparison…", self.export)
        self.status = banner(parent)
        self.table = Grid(parent, [("Passage", 145), ("Change", 100), ("Operation", 160), ("Model", 105),
                                   ("Updated fields", 250)], select=self.highlight)
        self.info = Details(parent, height=12)
        self.status.set("Choose an alternate manual catalog to compare by passage ID.")
        self.highlight(None)

    @staticmethod
    def cells(row):
        return row.identifier, row.status, row.operation, row.model, ", ".join(row.fields)

    def open(self):
        file = filedialog.askopenfilename(parent=self.parent, title="Choose candidate manual catalog",
                                          filetypes=[("JSON catalog", "*.json")])
        if file:
            self.load(Path(file))

    def load(self, path):
        try:
            chosen = candidate_file(path)
            rows = compare(self.active, chosen)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            self.status.set(str(error))
            return
        self.candidate = path
        self.rows = rows
        self.operation.configure(values=("All", *sorted(set(self.active.operations()) | set(chosen.operations()))))
        self.operation.current(0)
        self.filter()

    def filter(self):
        if not self.candidate:
            return
        rows = filter_changes(self.rows, operation=choice_value(self.operation), state=choice_value(self.state),
                              text=self.find.get())
        self.table.replace(rows, self.cells)
        status, _ = change_counts(rows)
        display = ", ".join(f"{status[key]} {key.lower()}" for key in ("Added", "Removed", "Changed") if key in status)
        self.status.set(f"{self.candidate.name} · {display or 'no matching changes'}")

    def highlight(self, row):
        self.info.show(change_details(row) if row else "Choose a changed passage to read both records and their conditions.")

    def export(self):
        fields = ("id", "change", "operation", "model", "fields", "previous_text", "candidate_text")
        rows = ((*self.cells(row), row.previous.text if row.previous else "",
                 row.current.text if row.current else "") for row in self.table.rows)
        export_table(self.parent, self.status, "catalog-comparison.csv", fields, rows)


class EditionMatrix:
    def __init__(self, parent, snapshots, manuals, open_citation):
        self.parent = parent
        self.snapshots = snapshots
        self.manuals = manuals
        self.open_citation = open_citation
        self.sources = editions(manuals)
        label(parent, "Coverage by source edition", heading=True).pack(anchor="w", pady=(0, 8))
        controls = toolbar(parent)
        values = sorted({row.publication for row in self.sources})
        self.publication = chooser(controls, "Publication", values, changed=self.publication_changed)
        self.edition = chooser(controls, "Edition", (), width=13, changed=self.reload)
        self.snapshot = chooser(controls, "Snapshot", ("All", *(item["id"] for item in snapshots.list())),
                                changed=self.reload)
        actions = toolbar(parent)
        self.operation = chooser(actions, "Operation", ("All", *manuals.operations()), changed=self.reload)
        self.unrelated = BooleanVar(parent, value=False)
        ttk.Checkbutton(actions, text="Include other models", variable=self.unrelated,
                        command=self.reload).pack(side="left", padx=(0, 9))
        button(actions, "Save coverage table…", self.export)
        button(actions, "View edition requirements…", self.show_requirements)
        self.status = banner(parent)
        self.table = Grid(parent, [("Snapshot", 134), ("Slot", 86), ("Model", 95), ("Serial", 105),
                                   ("Firmware", 100), ("Matches", 91), ("Unknown", 90), ("Excluded", 91)],
                          select=self.select, height=8)
        passage_bar = toolbar(parent)
        self.source_button = button(passage_bar, "Open cited passage", self.open_source)
        self.source_table = Grid(parent, [("Passage", 170), ("State", 120), ("Reason", 410)],
                                 select=self.select_source, open_entry=self.jump, height=7)
        self.notes = Details(parent, height=5)
        self.publication_changed()

    def publication_changed(self):
        options = tuple(row.edition for row in self.sources if row.publication == self.publication.get())
        self.edition.configure(values=options)
        if options:
            self.edition.current(0)
        self.reload()

    @staticmethod
    def cells(row):
        return (row.snapshot, row.slot, row.model, row.serial, row.firmware,
                len(row.matched), len(row.withheld), len(row.excluded))

    def reload(self):
        rows = inspect_edition(self.snapshots, self.manuals, self.publication.get(), self.edition.get(),
                               snapshot=choice_value(self.snapshot), operation=choice_value(self.operation),
                               include_unrelated=self.unrelated.get())
        self.table.replace(rows, self.cells)
        aggregate = coverage_totals(rows)
        self.status.set(f"{aggregate['positions']} locations · {aggregate['with_source']} with an applicable source · "
                        f"{aggregate['unconfirmed']} with unknown facts · {aggregate['uncovered']} excluded locations")

    def select(self, row):
        if row is None:
            entries = ()
        else:
            entries = (*((ident, "Applicable", "") for ident in row.matched),
                       *((ident, "Unknown facts", reason) for ident, reason in row.withheld),
                       *((ident, "Excluded", reason) for ident, reason in row.excluded))
        self.source_table.replace(entries, lambda row: row)

    def select_source(self, row):
        self.source_button.configure(state="normal" if row else "disabled")
        self.notes.show(self.manuals.locate(row[0]).text if row else
                        "Select a position and a passage in the table to read the original text.")

    def jump(self, row):
        if row:
            self.open_citation(row[0])

    def open_source(self):
        self.jump(self.source_table.current())

    def export(self):
        cols = ("publication", "edition", "snapshot", "slot", "model", "serial", "firmware",
                "matches", "unknown", "excluded", "matched_ids")
        rows = ((self.publication.get(), self.edition.get(), *self.cells(row), " ".join(row.matched))
                for row in self.table.rows)
        export_table(self.parent, self.status, "edition-coverage.csv", cols, rows)

    def show_requirements(self):
        rows = applicability_bands(self.manuals, self.publication.get(), self.edition.get(),
                                   choice_value(self.operation))
        pane = Toplevel(self.parent)
        pane.transient(self.parent.winfo_toplevel())
        pane.title("Edition applicability bands")
        pane.geometry("920x565")
        holder = ttk.Frame(pane, padding=13)
        holder.pack(fill="both", expand=True)
        label(holder, f"{self.publication.get()} · {self.edition.get()}", heading=True).pack(anchor="w", pady=(0, 8))
        controls = toolbar(holder)
        button(controls, "Close", pane.destroy)
        totals = banner(holder)
        totals.set(f"{len(rows)} different applicability bands")
        foot = ttk.Frame(holder)
        detail = Details(foot, height=7)

        def reveal(item):
            if item:
                self.open_citation(item.source_ids[0])
                pane.destroy()

        def report(item):
            if not item:
                detail.show("Select a firmware and serial band to read the catalog conditions.")
                return
            options = ", ".join(f"{key}={value}" for key, value in item.conditions) or "None"
            detail.show(f"{item.role} · {item.model}\nFirmware {item.firmware}\nSerials {item.serials}\n"
                        f"Required options: {options}\nSource passages: {', '.join(item.source_ids)}")

        view = Grid(holder, [("Role", 91), ("Model", 92), ("Firmware range", 148),
                             ("Serial range", 125), ("Options", 180), ("Sources", 120)],
                    select=report, open_entry=reveal, height=12)
        foot.pack(fill="x")
        view.replace(rows, lambda item: (item.role, item.model, item.firmware, item.serials,
                                         ", ".join(f"{key}={value}" for key, value in item.conditions),
                                         ", ".join(item.source_ids)))
        button(controls, "Open first passage", lambda: reveal(view.current()))

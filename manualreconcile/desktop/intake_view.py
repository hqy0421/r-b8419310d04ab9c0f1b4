"""Review candidate catalog diagnostics in the desktop desk."""

from pathlib import Path
from tkinter import filedialog

from ..manuals.intake import check
from .widgets import banner, button, chooser, choice_value, Details, entry, export_table, Grid, label, toolbar


class IntakeView:
    def __init__(self, parent, open_comparison):
        self.parent = parent
        self.open_comparison = open_comparison
        self.current = None
        label(parent, "Review a candidate catalog file", heading=True).pack(anchor="w", pady=(0, 8))
        actions = toolbar(parent)
        button(actions, "Open candidate catalog…", self.open)
        self.level = chooser(actions, "Finding level", ("All", "Error", "Warning"), changed=self.reload)
        self.comparison = button(actions, "Compare with active catalog", self.compare)
        button(actions, "Save diagnostics…", self.export)
        filters = toolbar(parent)
        self.query, name = entry(filters, "Filter findings", width=27)
        name.bind("<Return>", lambda _: self.reload())
        button(filters, "Apply filter", self.reload)
        self.status = banner(parent)
        self.table = Grid(parent, [("Row", 73), ("ID", 125), ("Level", 80), ("Kind", 108),
                                   ("Field", 132), ("Message", 340)], select=self.highlight)
        self.detail = Details(parent, height=8)
        self.reload()

    @staticmethod
    def cells(item):
        return item.row or "", item.identifier, item.level, item.kind, item.field, item.message

    def open(self):
        path = filedialog.askopenfilename(parent=self.parent, title="Open candidate manuals",
                                          filetypes=[("JSON", "*.json"), ("All files", "*.*")])
        if path:
            self.inspect(Path(path))

    def inspect(self, path):
        self.current = check(path)
        self.level.current(0)
        self.query.set("")
        self.reload()

    def reload(self):
        enabled = self.current and self.current.valid
        self.comparison.configure(state="normal" if enabled else "disabled")
        if not self.current:
            self.status.set("Choose the catalog file to inspect.")
            self.table.replace((), self.cells)
            return
        level = choice_value(self.level)
        words = self.query.get().casefold().split()
        out = []
        for row in self.current.findings:
            if level and level != row.level:
                continue
            haystack = " ".join((row.kind, row.identifier, row.field, row.message)).casefold()
            if all(word in haystack for word in words):
                out.append(row)
        self.table.replace(out, self.cells)
        issues = sum(item.level == "Error" for item in self.current.findings)
        self.status.set(f"{self.current.file.name} · {self.current.entries} passages · "
                        f"{issues} errors · {len(out)} shown")

    def highlight(self, row):
        self.detail.show(f"{row.level} in {row.field}\n\n{row.message}" if row else
                         "Select a diagnostic to inspect the problem location and what the field requires.")

    def compare(self):
        if self.current and self.current.valid:
            self.open_comparison(self.current.file)

    def export(self):
        if self.current:
            fields = ("file", "row", "id", "level", "kind", "field", "message")
            rows = ((self.current.file.name, *self.cells(item)) for item in self.table.rows)
            export_table(self.parent, self.status, "catalog-diagnostics.csv", fields, rows)

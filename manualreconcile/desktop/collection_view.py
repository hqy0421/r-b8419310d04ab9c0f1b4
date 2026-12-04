"""Group inspection questions and open their independent review results."""

import sqlite3
from tkinter import messagebox, ttk

from .widgets import banner, button, chooser, Details, entry, export_table, Grid, label, toolbar


class CollectionView:
    def __init__(self, parent, collection_store, open_review):
        self.parent = parent
        self.collection_store = collection_store
        self.open_review = open_review
        self.current = None
        self.pairs = []
        label(parent, "Review collections", heading=True).pack(anchor="w", pady=(0, 8))
        actions = toolbar(parent)
        self.query, field = entry(actions, "Find collection", width=20)
        field.bind("<Return>", lambda _: self.reload())
        button(actions, "Find", self.reload)
        button(actions, "New collection", self.clear)
        self.status = banner(parent)
        panes = ttk.Panedwindow(parent, orient="horizontal")
        panes.pack(fill="both", expand=True)
        browse = ttk.Frame(panes, padding=(0, 0, 6, 0))
        edit = ttk.Frame(panes, padding=(10, 0, 0, 0))
        panes.add(browse, weight=2)
        panes.add(edit, weight=3)
        self.collections = Grid(browse, [("Title", 164), ("Owner", 116), ("Checks", 74)],
                                select=self.select, height=7)
        self.purpose = Details(browse, height=9)
        self.build_editor(edit)
        group = toolbar(parent)
        button(group, "Open selected result", self.open_result)
        button(group, "Export collection report…", self.export)
        self.results = Grid(parent, [("Snapshot", 137), ("Operation", 145), ("State", 120),
                                     ("Slots", 78), ("Supported", 92), ("Reasons", 240)],
                            open_entry=self.jump, height=6)
        self.reload()
        self.select(None)

    def build_editor(self, edit):
        line = toolbar(edit)
        self.name, _ = entry(line, "Title", width=22)
        self.owner, _ = entry(line, "Owner", width=16)
        line = toolbar(edit)
        self.why, _ = entry(line, "Purpose", width=43)
        line = toolbar(edit)
        store = self.collection_store.log
        self.snapshot = chooser(line, "Snapshot", tuple(row["id"] for row in store.snapshots.list()), width=16)
        self.operation = chooser(line, "Operation", store.manuals.operations(), width=20)
        add_remove = toolbar(edit)
        button(add_remove, "Add check", self.add)
        button(add_remove, "Remove selected check", self.remove)
        self.pair_table = Grid(edit, [("Snapshot", 155), ("Operation", 185)], height=5)
        controls = toolbar(edit)
        button(controls, "Run review collection", self.run)
        button(controls, "Save collection", self.save)
        self.delete_button = button(controls, "Delete collection", self.discard)

    def reload(self):
        entries = self.collection_store.find(self.query.get())
        self.collections.replace(entries, lambda row: (row.title, row.owner, len(row.selected)))

    def select(self, item):
        self.current = item
        self.name.set(item.title if item else "")
        self.owner.set(item.owner if item else "")
        self.why.set(item.purpose if item else "")
        self.pairs = list(item.selected) if item else []
        self.purpose.show(f"{item.purpose}\n\nLast saved {item.updated}" if item else
                          "Select a named collection or enter a title and add reviews.")
        self.delete_button.configure(state="normal" if item else "disabled")
        self.rebuild()

    def clear(self):
        selected = self.collections.tree.selection()
        if selected:
            self.collections.tree.selection_remove(*selected)
        self.select(None)

    @staticmethod
    def result_cells(result):
        return result.snapshot, result.operation, result.status, result.slots, result.supported, ", ".join(result.reasons)

    def rebuild(self):
        self.pair_table.replace(self.pairs, lambda row: row)
        self.results.replace((), self.result_cells)

    def add(self):
        pair = (self.snapshot.get(), self.operation.get())
        if not all(pair):
            self.status.set("Select a registered snapshot and operation.")
            return
        if pair in self.pairs:
            self.status.set("The requested review is already in the collection.")
            return
        if len(self.pairs) >= 100:
            self.status.set("A collection may contain up to 100 independent reviews.")
            return
        self.pairs.append(pair)
        self.rebuild()

    def remove(self):
        row = self.pair_table.current()
        if row is not None:
            self.pairs.remove(row)
            self.rebuild()

    def run(self):
        if not self.pairs:
            self.status.set("Add a snapshot and operation before running the collection.")
            return
        results, unavailable, totals = self.collection_store.evaluate(self.pairs)
        self.results.replace(results, self.result_cells)
        message = f"{totals['checks']} checked · {totals['supported']} supported · {totals['unresolved']} need review"
        if unavailable:
            message += " · Unavailable: " + ", ".join(f"{snapshot}/{operation}" for snapshot, operation in unavailable)
        self.status.set(message)

    def save(self):
        try:
            item = self.collection_store.save(self.name.get(), self.why.get(), self.owner.get(), self.pairs, self.current)
        except (ValueError, sqlite3.Error) as error:
            self.status.set(str(error))
            return
        self.reload()
        self.select(item)
        self.status.set(f"Saved {item.title}.")

    def discard(self):
        item = self.current
        if item and messagebox.askyesno("Delete review collection", f"Delete “{item.title}”?", parent=self.parent):
            try:
                self.collection_store.remove(item)
            except (ValueError, sqlite3.Error) as error:
                self.status.set(str(error))
                return
            self.reload()
            self.select(None)
            self.status.set("Collection deleted.")

    def jump(self, row):
        if row:
            self.open_review(row.snapshot, row.operation)

    def open_result(self):
        self.jump(self.results.current())

    def export(self):
        if not self.results.rows:
            self.status.set("Run the collection before exporting its results.")
            return
        fields = ("collection", "snapshot", "operation", "state", "slots", "supported_slots", "reasons")
        rows = ((self.name.get(), *self.result_cells(row)) for row in self.results.rows)
        export_table(self.parent, self.status, "collection-review.csv", fields, rows)

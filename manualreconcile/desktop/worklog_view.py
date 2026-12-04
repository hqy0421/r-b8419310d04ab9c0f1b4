"""Read and maintain discussion notes about an equipment review."""

import sqlite3
import tkinter as tk
from tkinter import ttk

from ..review.worklog import STATES, TOPICS
from .widgets import banner, button, chooser, choice_value, entry, explain, export_table, Grid, label, toolbar


class LogView:
    def __init__(self, parent, log, open_review, open_citation):
        self.parent = parent
        self.log = log
        self.open_review = open_review
        self.open_citation = open_citation
        self.record = None
        snapshots = tuple(row["id"] for row in log.snapshots.list())
        operations = tuple(log.manuals.operations())
        label(parent, "Review register", heading=True).pack(anchor="w", pady=(0, 8))
        filters = toolbar(parent)
        self.snapshot_filter = chooser(filters, "Snapshot", ("All", *snapshots), changed=self.reload)
        self.stage_filter = chooser(filters, "Stage", ("All", *STATES), width=11, changed=self.reload)
        self.topic_filter = chooser(filters, "Topic", ("All", *TOPICS), changed=self.reload)
        find = toolbar(parent)
        self.text_filter, control = entry(find, "Find notes", width=22)
        control.bind("<Return>", lambda _: self.reload())
        button(find, "Find", self.reload)
        button(find, "New note", self.new)
        button(find, "Save list…", self.export)
        self.status = banner(parent)
        panes = ttk.Panedwindow(parent, orient="horizontal")
        panes.pack(fill="both", expand=True)
        left = ttk.Frame(panes, padding=(0, 0, 5, 0))
        right = ttk.Frame(panes, padding=(12, 0, 0, 0))
        panes.add(left, weight=2)
        panes.add(right, weight=3)
        self.table = Grid(left, [("Title", 180), ("Owner", 125), ("Stage", 100), ("Snapshot", 125)],
                          select=self.highlight, open_entry=self.load, height=16)
        self.build_form(right, snapshots, operations)
        self.reload()
        self.new()

    def build_form(self, panel, snapshots, operations):
        line = toolbar(panel)
        self.title, _ = entry(line, "Title", width=28)
        self.owner, _ = entry(line, "Owner", width=15)
        slide = toolbar(panel)
        self.snapshot = chooser(slide, "Snapshot", snapshots, width=16, changed=self.change_snapshot)
        self.operation = chooser(slide, "Operation", operations, width=20, changed=self.update_citations)
        line = toolbar(panel)
        self.slot = chooser(line, "Slot", ("",), width=11, changed=self.update_citations)
        self.citation = chooser(line, "Passage", ("",), width=25)
        line = toolbar(panel)
        self.topic = chooser(line, "Topic", TOPICS, width=20)
        self.state = chooser(line, "Stage", STATES, width=12)
        label(panel, "Review notes").pack(anchor="w")
        self.notes = tk.Text(panel, height=8, wrap="word", padx=7, pady=6)
        self.notes.pack(fill="both", expand=True, pady=(4, 8))
        line = toolbar(panel)
        button(line, "Save note", self.save)
        button(line, "Open related review", self.jump_review)
        button(line, "Open attached passage", self.jump_citation)
        self.hint = banner(panel)

    def change_snapshot(self):
        if not self.snapshot.get():
            return
        previous = self.slot.get()
        rows = ("", *(row.slot for row in self.log.snapshots.get(self.snapshot.get()).components))
        self.slot.configure(values=rows)
        self.slot.set(previous if previous in rows else "")
        self.update_citations()

    def update_citations(self):
        prior = self.citation.get()
        candidates = ("", *self.log.candidates(self.snapshot.get(), self.operation.get(), self.slot.get()))
        self.citation.configure(values=candidates)
        self.citation.set(prior if prior in candidates else "")

    def new(self):
        if getattr(self, "table", None) and self.table.tree.selection():
            self.table.tree.selection_remove(*self.table.tree.selection())
        self.load(None)

    def load(self, row):
        self.record = row
        self.title.set(row.title if row else "")
        self.owner.set(row.owner if row else "")
        self.notes.delete("1.0", "end")
        if row:
            self.snapshot.set(row.snapshot)
            self.operation.set(row.operation)
        elif self.snapshot.cget("values") and self.operation.cget("values"):
            self.snapshot.current(0)
            self.operation.current(0)
        self.change_snapshot()
        self.slot.set(row.slot if row else "")
        self.update_citations()
        self.citation.set(row.citation if row else "")
        self.topic.set(row.topic if row else TOPICS[0])
        self.state.set(row.state if row else STATES[0])
        if row:
            self.notes.insert("1.0", row.notes)
            self.hint.set(f"Note {row.id} · edited {row.updated} · revision {row.revision}")
        else:
            self.hint.set("New note")

    def jump_review(self):
        if self.snapshot.get() and self.operation.get():
            before = {row["id"] for row in self.log.snapshots.list()}
            if self.snapshot.get() not in before or self.operation.get() not in self.log.manuals.operations():
                self.hint.set("This saved note refers to inputs missing from the active catalogs.")
                return
            self.open_review(self.snapshot.get(), self.operation.get())

    def jump_citation(self):
        if self.citation.get():
            try:
                self.log.manuals.locate(self.citation.get())
            except KeyError:
                self.hint.set("The attached passage is missing from the active catalog.")
            else:
                self.open_citation(self.citation.get())

    def reload(self):
        rows = self.log.find(snapshot=choice_value(self.snapshot_filter), state=choice_value(self.stage_filter),
                             topic=choice_value(self.topic_filter), query=self.text_filter.get())
        self.table.replace(rows, lambda row: (row.title, row.owner, row.state, row.snapshot))
        self.status.set(f"{len(rows)} review notes match.")

    def highlight(self, selected):
        if selected is not None:
            self.load(selected)

    def save(self):
        data = {
            "title": self.title.get(), "owner": self.owner.get(), "notes": self.notes.get("1.0", "end-1c"),
            "snapshot": self.snapshot.get(), "operation": self.operation.get(),
            "slot": self.slot.get(), "citation": self.citation.get(),
            "topic": self.topic.get(), "state": self.state.get(),
        }
        try:
            saved = self.log.save(data, self.record)
        except (ValueError, OSError, sqlite3.Error) as error:
            self.hint.set(str(error))
            return
        self.reload()
        self.load(saved)
        self.status.set(f"Saved review note {saved.id}.")

    def export(self):
        fields = ("id", "snapshot", "operation", "slot", "citation", "title", "topic", "state",
                  "owner", "notes", "created", "updated", "revision")
        rows = (tuple(getattr(row, column) for column in fields) for row in self.table.rows)
        export_table(self.parent, self.status, "review-register.csv", fields, rows)

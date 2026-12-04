"""Inspect where original manual passages are used by verified packet files."""

from tkinter import ttk

from ..packets.citations import citations_summary, entries, occurrences
from .widgets import banner, button, chooser, choice_value, Details, entry, explain, export_table, Grid, label, toolbar


class PacketCitations:
    def __init__(self, parent, packet_view, snapshots, manuals, open_source):
        self.parent = parent
        self.packet_view = packet_view
        self.snapshots = snapshots
        self.manuals = manuals
        self.open_source = open_source
        self.rows = ()
        self.issues = ()
        label(parent, "Packet citation register", heading=True).pack(anchor="w", pady=(0, 8))
        actions = toolbar(parent)
        button(actions, "Read verified packet citations", self.collect)
        self.publication = chooser(actions, "Publication", ("All",), changed=self.on_publication)
        self.edition = chooser(actions, "Edition", ("All",), width=13, changed=self.filter)
        second = toolbar(parent)
        self.search, edit = entry(second, "Find citation", width=24)
        edit.bind("<Return>", lambda _: self.filter())
        button(second, "Apply filter", self.filter)
        self.goto = button(second, "Open original passage", self.jump)
        button(second, "Save citations…", self.export)
        self.status = banner(parent)
        self.table = Grid(parent, [("Source", 135), ("Publication", 124), ("Edition", 88),
                                   ("Page", 59), ("Slot", 77), ("Snapshot", 121), ("File", 194)],
                          select=self.show, open_entry=self.activate)
        self.detail = Details(parent, height=10)
        self.collect()

    @staticmethod
    def cells(row):
        return row.source, row.publication, row.edition, row.page, row.slot, row.snapshot, row.file

    def collect(self):
        self.rows, self.issues = entries(self.packet_view.results, self.snapshots, self.manuals)
        publications = tuple(sorted({item.publication for item in self.rows}))
        self.publication.configure(values=("All", *publications))
        self.publication.current(0)
        self.on_publication()

    def on_publication(self):
        chosen = choice_value(self.publication)
        options = sorted({row.edition for row in self.rows if chosen is None or row.publication == chosen})
        self.edition.configure(values=("All", *options))
        self.edition.current(0)
        self.filter()

    def filter(self):
        selected = occurrences(self.rows, publication=choice_value(self.publication),
                               edition=choice_value(self.edition), query=self.search.get())
        self.table.replace(selected, self.cells)
        summary = citations_summary(selected)
        self.status.set(f"{summary['rows']} uses · {summary['citations']} sources · "
                        f"{summary['cross_files']} cited in multiple files · {len(self.issues)} files changed or unavailable")

    def show(self, row):
        self.goto.configure(state="normal" if row else "disabled")
        if row:
            reference = explain([("Original passage", f"{row.source} · {row.section} ¶{row.paragraph}"),
                                 ("Verified packet", f"{row.file} ({row.operation})"),
                                 ("Location", f"{row.publication} {row.edition}, page {row.page}")])
            self.detail.show(f"{reference}\n\n{row.quote}")
        elif self.issues:
            self.detail.show("\n".join(f"{file} · {issue}" for file, issue in self.issues))
        else:
            self.detail.show("Verify packet files in the Packets tab, then read their citations here.")

    def jump(self):
        self.activate(self.table.current())

    def activate(self, item):
        if item:
            self.open_source(item.source)

    def export(self):
        fields = ("source", "publication", "edition", "page", "slot", "snapshot", "file", "operation", "section", "paragraph", "quote")
        result = ((*self.cells(row), row.operation, row.section, row.paragraph, row.quote) for row in self.table.rows)
        export_table(self.parent, self.status, "packet-citations.csv", fields, result)

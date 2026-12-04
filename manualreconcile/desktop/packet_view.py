"""Verify selected packets without changing the original JSON files."""

from pathlib import Path
from tkinter import filedialog

from ..packets.audit import audit_directory, audit_summary, inspect_packet
from .widgets import banner, button, chooser, Details, explain, export_table, Grid, label, toolbar


class PacketView:
    def __init__(self, parent, snapshots, manuals):
        self.parent = parent
        self.snapshots = snapshots
        self.manuals = manuals
        self.results = ()
        label(parent, "Packet verification", heading=True).pack(anchor="w", pady=(0, 8))
        commands = toolbar(parent)
        button(commands, "Choose packet files…", self.choose_files)
        button(commands, "Choose directory…", self.choose_directory)
        self.scope = chooser(commands, "Result", ("All", "Verified", "Failed"), changed=self.apply_filter)
        button(commands, "Export verification table…", self.export)
        self.status = banner(parent)
        self.table = Grid(parent, [("File", 180), ("State", 115), ("Reason", 170), ("Snapshot", 129),
                                  ("Operation", 140), ("Citation count", 125)], select=self.show)
        self.details = Details(parent, height=10)
        self.apply_filter()

    @staticmethod
    def cells(item):
        return (item.target.name, "Verified" if item.valid else "Failed", item.reason,
                item.snapshot, item.operation, item.citations)

    def apply_filter(self):
        scope = self.scope.current()
        rows = tuple(item for item in self.results if scope == 0 or item.valid == (scope == 1))
        self.table.replace(rows, self.cells)
        summary = audit_summary(rows)
        duplicate_copies = sum(len(names) - 1 for names in summary["duplicates"].values())
        self.status.set(f"{summary['checked']} files · {summary['verified']} verified · "
                        f"{summary['failed']} failed · {duplicate_copies} duplicate verified copies")

    def set_files(self, paths):
        self.results = tuple(inspect_packet(item, self.snapshots, self.manuals) for item in paths)
        self.apply_filter()

    def choose_files(self):
        names = filedialog.askopenfilenames(parent=self.parent, title="Choose packet files",
                                            filetypes=[("JSON", "*.json"), ("All files", "*.*")])
        if names:
            self.set_files(map(Path, names))

    def choose_directory(self):
        selected = filedialog.askdirectory(parent=self.parent, title="Choose packet directory")
        if selected:
            try:
                self.results = audit_directory(selected, self.snapshots, self.manuals)
            except ValueError as error:
                self.status.set(str(error))
            else:
                self.apply_filter()

    def show(self, row):
        if row is None:
            self.details.show("Select a result to view its checksum, citation paths or import error.")
            return
        source = explain([("File", row.target), ("Verification", row.reason), ("Checksum", row.digest or "—")])
        self.details.show("\n".join((source, *row.notes)))

    def export(self):
        fields = ("file", "state", "reason", "snapshot", "operation", "citations", "sha256")
        records = ((*self.cells(row), row.digest) for row in self.table.rows)
        export_table(self.parent, self.status, "packet-verification.csv", fields, records)

"""Explore source evidence and move a supported review into packet verification."""

from pathlib import Path
from tkinter import filedialog, ttk

from ..evidence.overview import filter_components, overview, reason_counts
from ..packets import PacketBlocked, make, verify
from ..packets.reports import save_document
from ..review import LocalProposer, review
from ..review.readiness import blockers, report, totals
from .widgets import banner, button, chooser, choice_value, Details, entry, explain, export_table, Grid, label, toolbar


class EvidenceView:
    def __init__(self, parent, snapshots, manuals, open_citation):
        self.parent = parent
        self.snapshots = snapshots
        self.manuals = manuals
        self.open_citation = open_citation
        self.context = None
        label(parent, "Evidence review", heading=True).pack(anchor="w", pady=(0, 8))
        controls = toolbar(parent)
        self.snapshot = chooser(controls, "Snapshot", tuple(row["id"] for row in snapshots.list()),
                                changed=self.update_slots)
        self.operation = chooser(controls, "Operation", manuals.operations(), changed=self.update_slots)
        self.slot = chooser(controls, "Slot", ("All",), width=13, changed=self.reload)
        self.stage = chooser(controls, "Evidence", ("All", "applicable", "undetermined", "excluded", "superseded"),
                             width=15, changed=self.reload)
        actions = toolbar(parent)
        self.query, search = entry(actions, "Find", width=19)
        search.bind("<Return>", lambda _: self.reload())
        button(actions, "Search", self.reload)
        button(actions, "Save evidence…", self.export)
        self.open_button = button(actions, "Open cited passage", self.open_current)
        self.status = banner(parent)
        views = ttk.Notebook(parent)
        views.pack(fill="both", expand=True)
        evidence = ttk.Frame(views, padding=8)
        summary = ttk.Frame(views, padding=8)
        views.add(evidence, text="Passages")
        views.add(summary, text="Reasons and slots")
        self.table = Grid(evidence, [("Slot", 87), ("Status", 115), ("Passage", 142), ("Edition", 100),
                                      ("Page", 70), ("Action", 140), ("Reasons", 270)],
                          select=self.show_evidence, open_entry=self.open_row)
        self.reason_table = Grid(summary, [("Slot", 100), ("Status", 128), ("Reason", 240), ("Count", 90)])
        self.slot_table = Grid(summary, [("Slot", 88), ("Model", 110), ("Firmware", 94), ("Serial", 90),
                                          ("Applicable", 90), ("Unknown", 90), ("Excluded", 90),
                                          ("Superseded", 90)], height=4)
        self.details = Details(parent, height=9)
        self.update_slots()

    @staticmethod
    def cells(row):
        return (row.slot, row.status, row.source_id, row.edition, row.page, row.action, "; ".join(row.reasons))

    def update_slots(self):
        current = self.slot.get()
        if not self.snapshot.get() or not self.operation.get():
            return
        equipment = self.snapshots.get(self.snapshot.get())
        active = tuple(row["slot"] for row in filter_components(equipment, self.operation.get(), self.manuals))
        self.slot.configure(values=("All", *active))
        self.slot.set(current if current in active else "All")
        self.reload()

    def reload(self):
        if not self.snapshot.get() or not self.operation.get():
            self.status.set("A registered snapshot and operation are required.")
            return
        equipment = self.snapshots.get(self.snapshot.get())
        operation = self.operation.get()
        self.context = equipment
        rows = overview(equipment, operation, self.manuals, slot=choice_value(self.slot),
                        status=choice_value(self.stage), text=self.query.get())
        self.table.replace(rows, self.cells)
        self.reason_table.replace(reason_counts(rows), lambda row: row)
        slots = filter_components(equipment, operation, self.manuals)
        self.slot_table.replace(slots, lambda row: (row["slot"], row["model"], row["firmware"], row["serial"],
            row["counts"]["applicable"], row["counts"]["undetermined"], row["counts"]["excluded"], row["counts"]["superseded"]))
        self.status.set(f"{equipment.label} · {operation} · {len(rows)} passage findings")

    def focus_review(self, snapshot, operation):
        self.snapshot.set(snapshot)
        self.operation.set(operation)
        self.slot.set("All")
        self.stage.current(0)
        self.query.set("")
        self.update_slots()

    def show_evidence(self, row):
        self.open_button.configure(state="normal" if row else "disabled")
        if row:
            source = self.manuals.locate(row.source_id)
            summary = explain([("Equipment slot", row.slot), ("Eligibility", row.status),
                               ("Source", f"{row.publication} · {row.edition}"),
                               ("Location", f"page {source.page}, {source.section}, paragraph {source.paragraph}"),
                               ("Reasons", ", ".join(row.reasons) or "All conditions met")])
            self.details.show(f"{summary}\n\n{row.quote}")
        else:
            self.details.show("Select a passage to see the exact quotation and the applicability reasons.")

    def open_row(self, row):
        if row:
            self.open_citation(row.source_id)

    def open_current(self):
        self.open_row(self.table.current())

    def export(self):
        columns = ("snapshot", "operation", "slot", "status", "source_id", "edition", "page", "action", "reasons", "quote")
        rows = ((row.snapshot, row.operation, *self.cells(row), row.quote) for row in self.table.rows)
        export_table(self.parent, self.status, "evidence-review.csv", columns, rows)


class DecisionView:
    def __init__(self, parent, snapshots, manuals, open_evidence, open_citation):
        self.parent = parent
        self.snapshots = snapshots
        self.manuals = manuals
        self.open_evidence = open_evidence
        self.open_citation = open_citation
        self.proposer = LocalProposer()
        self.current = None
        label(parent, "Review and issue a packet", heading=True).pack(anchor="w", pady=(0, 8))
        top = toolbar(parent)
        self.snapshot = chooser(top, "Snapshot", tuple(item["id"] for item in snapshots.list()), changed=self.clear)
        self.operation = chooser(top, "Operation", manuals.operations(), changed=self.clear)
        button(top, "Run review", self.run)
        second = toolbar(parent)
        self.check_evidence = button(second, "Inspect evidence", self.explain_evidence)
        self.export_button = button(second, "Save verified packet…", self.export)
        button(second, "Save internal review table…", self.report)
        self.status = banner(parent)
        self.units = Grid(parent, [("Slot", 132), ("Decision", 140), ("Citation count", 110), ("Reasons", 370)],
                          select=self.show_unit, height=7)
        self.citations = Grid(parent, [("ID", 145), ("Publication", 160), ("Edition", 96),
                                       ("Page", 70), ("Section", 165)], select=self.show_source,
                              open_entry=self.open_source, height=4)
        self.details = Details(parent, height=7)
        self.clear()

    def clear(self):
        self.current = None
        self.units.replace([], self.unit_values)
        self.citations.replace([], self.citation_values)
        self.export_button.configure(state="disabled")
        self.status.set("Choose a snapshot and operation, then run review.")

    @staticmethod
    def unit_values(row):
        return row["slot"], row["status"], len(row["citations"]), ", ".join(row["reasons"])

    @staticmethod
    def citation_values(row):
        return row["id"], row["publication"], row["edition"], row["page"], row["section"]

    def selected(self):
        snapshot = self.snapshots.get(self.snapshot.get())
        operation = self.operation.get()
        if operation not in self.manuals.operations():
            raise KeyError(operation)
        return snapshot, operation

    def check(self, snapshot, operation):
        self.snapshot.set(snapshot)
        self.operation.set(operation)
        self.run()

    def run(self):
        try:
            snapshot, operation = self.selected()
        except KeyError:
            self.status.set("A registered snapshot and operation are required.")
            return
        self.current = review(snapshot, operation, self.manuals, self.proposer)
        units = self.current["units"]
        self.units.replace(units, self.unit_values)
        ready = self.current["status"] == "supported"
        self.export_button.configure(state="normal" if ready else "disabled")
        message = ", ".join(self.current["reasons"]) or f"{len(units)} reviewed positions"
        self.status.set(f"{snapshot.label} · {operation} · {self.current['status']} · {message}")

    def show_unit(self, entry):
        self.citations.replace(entry["citations"] if entry else [], self.citation_values)
        if entry and entry["reasons"]:
            self.details.show("\n".join(entry["reasons"]) + "\nOpen evidence to read the underlying passages.")

    def show_source(self, citation):
        self.details.show(citation["quote"] if citation else "Select a citation for its original wording.")

    def open_source(self, citation):
        if citation:
            self.open_citation(citation["id"])

    def explain_evidence(self):
        if self.snapshot.get() and self.operation.get():
            self.open_evidence(self.snapshot.get(), self.operation.get())

    def export(self):
        if not self.current or self.current["status"] != "supported":
            return
        try:
            snapshot, operation = self.selected()
            packet = make(snapshot, operation, self.manuals, self.proposer)
            accepted = verify(packet, self.snapshots, self.manuals)
            if not accepted["valid"]:
                raise ValueError(f"Packet verification failed: {accepted['reason']}")
            selected = filedialog.asksaveasfilename(parent=self.parent, initialfile=f"{snapshot.id}-{operation}.json",
                                                    defaultextension=".json", filetypes=[("JSON", "*.json")])
            if selected:
                save_document(Path(selected), packet)
                self.status.set(f"Verified packet saved to {Path(selected).name}.")
        except (KeyError, OSError, ValueError, PacketBlocked) as error:
            self.status.set(str(error))

    def report(self):
        if not self.current:
            self.status.set("Run a review before saving its table.")
            return
        fields = ("snapshot", "operation", "slot", "status", "citation_count", "reasons")
        rows = ((self.current["snapshot"], self.current["operation"], *self.unit_values(row))
                for row in self.units.rows)
        export_table(self.parent, self.status, "internal-review.csv", fields, rows)


class ReadinessView:
    def __init__(self, parent, snapshots, manuals, open_review):
        self.parent = parent
        self.catalog = snapshots
        self.manuals = manuals
        self.open_review = open_review
        label(parent, "Review readiness by operation", heading=True).pack(anchor="w", pady=(0, 8))
        controls = toolbar(parent)
        self.snapshot = chooser(controls, "Snapshot", ("All", *(row["id"] for row in snapshots.list())),
                                changed=self.reload)
        self.operation = chooser(controls, "Operation", ("All", *manuals.operations()), changed=self.reload)
        self.state = chooser(controls, "Decision", ("All", "supported", "needs_review"), changed=self.reload)
        actions = toolbar(parent)
        self.open_button = button(actions, "Open selected review", self.open_current)
        button(actions, "Save readiness table…", self.export)
        self.status = banner(parent)
        self.table = Grid(parent, [("Snapshot", 144), ("Operation", 154), ("Decision", 135), ("Slots", 72),
                                   ("Supported", 88), ("Citations", 90), ("Blockers", 230)],
                          select=self.inspect, open_entry=self.open_item)
        self.detail = Details(parent, height=6)
        self.reload()

    @staticmethod
    def cells(row):
        return row.snapshot, row.operation, row.status, row.slots, row.supported, row.citations, ", ".join(row.reasons)

    def reload(self):
        rows = report(self.catalog, self.manuals, snapshot=choice_value(self.snapshot),
                      operation=choice_value(self.operation), state=choice_value(self.state))
        summary = totals(rows)
        self.table.replace(rows, self.cells)
        self.status.set(f"{summary['checks']} combinations · {summary['supported']} supported · "
                        f"{summary['unresolved']} need review · {summary['citations']} verified citations")

    def inspect(self, item):
        self.open_button.configure(state="normal" if item else "disabled")
        if item:
            self.detail.show(f"{item.snapshot} · {item.operation}\n" +
                             "\n".join(item.reasons or ("All reviewed positions supported.",)))
        else:
            counts = blockers(self.table.rows)
            self.detail.show("\n".join(f"{count} combinations · {reason}" for reason, count in counts) or
                             "No blockers in this selection.")

    def open_item(self, item):
        if item:
            self.open_review(item.snapshot, item.operation)

    def open_current(self):
        self.open_item(self.table.current())

    def export(self):
        fields = ("snapshot", "operation", "status", "slots", "supported_slots", "citations", "blockers")
        export_table(self.parent, self.status, "readiness.csv", fields, map(self.cells, self.table.rows))

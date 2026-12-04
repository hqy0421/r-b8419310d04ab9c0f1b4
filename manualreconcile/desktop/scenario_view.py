"""Run non-publishing trial reviews for maintenance planning."""

from tkinter import BooleanVar, ttk

from ..review.scenarios import find_slot, preview, summary
from .widgets import banner, button, chooser, Details, display_options, entry, explain, export_table, Grid, label, toolbar


class ScenarioView:
    def __init__(self, parent, snapshots, manuals, open_citation):
        self.parent = parent
        self.snapshots = snapshots
        self.manuals = manuals
        self.open_citation = open_citation
        self.current = None
        label(parent, "Applicability trial", heading=True).pack(anchor="w", pady=(0, 8))
        line = toolbar(parent)
        self.snapshot = chooser(line, "Snapshot", tuple(row["id"] for row in snapshots.list()), changed=self.update_slots)
        self.operation = chooser(line, "Operation", manuals.operations(), changed=self.invalidate)
        self.slot = chooser(line, "Changed slot", (), width=11, changed=self.show_asset)
        condition = toolbar(parent)
        self.version, version = entry(condition, "Trial firmware", width=12)
        self.serial, serial = entry(condition, "Trial serial", width=12)
        self.option, key = entry(condition, "Option", width=15)
        self.value, value = entry(condition, "Value", width=18)
        for field in (version, serial, key, value):
            field.bind("<KeyRelease>", lambda _: self.invalidate())
        actions = toolbar(parent)
        self.drop = BooleanVar(parent)
        ttk.Checkbutton(actions, text="Treat option as unknown", variable=self.drop,
                        command=self.invalidate).pack(side="left", padx=(0, 9))
        button(actions, "Run trial", self.run)
        self.export_button = button(actions, "Save comparison…", self.export)
        self.source_button = button(actions, "Open cited passage", self.open_source)
        self.status = banner(parent)
        self.asset = banner(parent)
        self.outcomes = Grid(parent, [("Slot", 90), ("Registered outcome", 160), ("Trial outcome", 152),
                                      ("Registered citations", 170), ("Trial citations", 130)],
                             select=self.unit, height=5)
        self.sources = Grid(parent, [("Slot", 85), ("Source", 133), ("Registered evidence", 145),
                                     ("Trial evidence", 140), ("Trial reasons", 300)],
                            select=self.source, open_entry=self.reveal, height=8)
        self.detail = Details(parent, height=7)
        self.update_slots()

    def update_slots(self):
        if not self.snapshot.get():
            return
        base = self.snapshots.get(self.snapshot.get())
        self.slot.configure(values=tuple(row.slot for row in base.components))
        if base.components:
            self.slot.current(0)
        self.show_asset()

    def show_asset(self):
        if self.snapshot.get() and self.slot.get():
            component = find_slot(self.snapshots.get(self.snapshot.get()), self.slot.get())
            options = display_options(component.options)
            self.asset.set(f"Registered {component.model} · serial {component.serial} · firmware {component.firmware} · {options}")
        self.invalidate()

    def invalidate(self):
        self.current = None
        self.outcomes.replace((), self.unit_cells)
        self.sources.replace((), self.source_cells)
        self.export_button.configure(state="disabled")
        self.status.set("Enter trial values and run a comparison with the registered equipment.")

    @staticmethod
    def unit_cells(row):
        return row["slot"], row["before"], row["after"], row["before_citations"], row["after_citations"]

    @staticmethod
    def source_cells(row):
        return row.slot, row.source, row.previous, row.trial, ", ".join(row.trial_reasons)

    def run(self):
        try:
            snapshot = self.snapshots.get(self.snapshot.get())
            serial_text = self.serial.get().strip()
            self.current = preview(snapshot, self.operation.get(), self.manuals, self.slot.get(),
                                   version=self.version.get().strip() or None,
                                   serial=int(serial_text) if serial_text else None,
                                   key=self.option.get().strip() or None, value=self.value.get(),
                                   drop=self.drop.get())
        except (KeyError, ValueError) as error:
            self.status.set(str(error))
            self.current = None
            self.outcomes.replace((), self.unit_cells)
            self.sources.replace((), self.source_cells)
            self.export_button.configure(state="disabled")
            return
        self.outcomes.replace(summary(self.current), self.unit_cells)
        self.sources.replace(self.current.differences, self.source_cells)
        self.export_button.configure(state="normal")
        self.status.set(f"{self.current.before_review['status']} → {self.current.after_review['status']} · "
                        f"{len(self.current.differences)} changes to evidence eligibility")

    def unit(self, record):
        if record:
            previous = ", ".join(record["reasons_before"]) or "No blockers"
            current = ", ".join(record["reasons_after"]) or "No blockers"
            self.detail.show(explain([("Slot", record["slot"]), ("Registered", previous), ("Trial", current)]))

    def source(self, record):
        self.source_button.configure(state="normal" if record else "disabled")
        if record:
            previous = ", ".join(record.previous_reasons) or "None"
            changed = ", ".join(record.trial_reasons) or "None"
            self.detail.show(explain([("Source", record.source), ("Registered reasons", previous),
                                      ("Trial reasons", changed)]) + "\n\n" + record.text)

    def reveal(self, record):
        if record:
            self.open_citation(record.source)

    def open_source(self):
        self.reveal(self.sources.current())

    def export(self):
        if not self.current:
            return
        fields = ("snapshot", "operation", "trial_slot", "slot", "source", "registered", "trial", "trial_reasons", "quote")
        rows = ((self.current.snapshot, self.current.operation, self.current.slot, *self.source_cells(item), item.text)
                for item in self.sources.rows)
        export_table(self.parent, self.status, "trial-evidence.csv", fields, rows)

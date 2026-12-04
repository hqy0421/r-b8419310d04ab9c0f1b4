"""Tk controls used by the catalog, evidence and packet views."""

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ..packets.reports import save_rows


def label(parent, value, *, heading=False):
    style = "Heading.TLabel" if heading else "TLabel"
    return ttk.Label(parent, text=value, style=style, wraplength=980)


def entry(parent, name, initial="", width=20):
    ttk.Label(parent, text=name).pack(side="left", padx=(0, 4))
    value = tk.StringVar(parent, value=initial)
    control = ttk.Entry(parent, textvariable=value, width=width)
    control.pack(side="left", padx=(0, 10))
    return value, control


def chooser(parent, name, values, *, width=19, changed=None):
    ttk.Label(parent, text=name).pack(side="left", padx=(0, 5))
    box = ttk.Combobox(parent, values=values, width=width, state="readonly")
    box.pack(side="left", padx=(0, 10))
    if values:
        box.current(0)
    if changed:
        box.bind("<<ComboboxSelected>>", lambda _: changed())
    return box


def toolbar(parent):
    line = ttk.Frame(parent, padding=(0, 0, 0, 7))
    line.pack(fill="x")
    return line


def button(parent, title, command):
    control = ttk.Button(parent, text=title, command=command)
    control.pack(side="left", padx=(0, 6))
    return control


def banner(parent):
    state = tk.StringVar(parent)
    ttk.Label(parent, textvariable=state, wraplength=950, padding=(2, 6)).pack(anchor="w")
    return state


class Details:
    def __init__(self, parent, height=9):
        block = ttk.Frame(parent)
        block.pack(fill="x", pady=(8, 0))
        self.note = tk.Text(block, height=height, wrap="word", padx=9, pady=8, borderwidth=1, relief="solid")
        scroll = ttk.Scrollbar(block, command=self.note.yview)
        scroll.pack(side="right", fill="y")
        self.note.configure(yscrollcommand=scroll.set, state="disabled")
        self.note.pack(fill="both", expand=True)

    def show(self, contents):
        self.note.configure(state="normal")
        self.note.delete("1.0", "end")
        self.note.insert("1.0", contents)
        self.note.configure(state="disabled")


class Grid:
    def __init__(self, parent, columns, select=None, open_entry=None, height=14):
        self.rows = []
        self.render = None
        self.order = {}
        self.select = select
        view = ttk.Frame(parent)
        view.pack(fill="both", expand=True)
        keys = [str(index) for index in range(len(columns))]
        self.tree = ttk.Treeview(view, columns=keys, show="headings", selectmode="browse", height=height)
        vertical = ttk.Scrollbar(view, orient="vertical", command=self.tree.yview)
        horizontal = ttk.Scrollbar(view, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        view.rowconfigure(0, weight=1)
        view.columnconfigure(0, weight=1)
        for index, (caption, width) in enumerate(columns):
            key = str(index)
            self.tree.heading(key, text=caption, command=lambda pos=index: self.sort(pos))
            self.tree.column(key, width=width, minwidth=min(width, 56))
        if select:
            self.tree.bind("<<TreeviewSelect>>", lambda _: select(self.current()))
        if open_entry:
            self.tree.bind("<Double-1>", lambda _: open_entry(self.current()))
            self.tree.bind("<Return>", lambda _: open_entry(self.current()))

    def current(self):
        items = self.tree.selection()
        if not items:
            return None
        position = int(items[0])
        if position < len(self.rows):
            return self.rows[position]
        return None

    def replace(self, rows, render):
        self.rows = list(rows)
        self.render = render
        self.order.clear()
        self.fill()

    def fill(self, selected=None):
        children = self.tree.get_children()
        if children:
            self.tree.delete(*children)
        for index, row in enumerate(self.rows):
            key = str(index)
            self.tree.insert("", "end", iid=key, values=self.render(row))
            if row is selected:
                self.tree.selection_set(key)
                self.tree.see(key)
        if self.select:
            self.select(self.current())

    def sort(self, index):
        if self.render is None:
            return
        selected = self.current()
        direction = not self.order.get(index, True)
        self.order[index] = direction

        def key(item):
            value = self.render(item)[index]
            return (0, value) if isinstance(value, (float, int)) else (1, str(value).casefold())

        self.rows.sort(key=key, reverse=direction)
        self.fill(selected)


def export_table(parent, status, initial, columns, records):
    chosen = filedialog.asksaveasfilename(parent=parent, title="Export review table", initialfile=initial,
                                          defaultextension=".csv", filetypes=[("CSV", "*.csv")])
    if not chosen:
        return
    try:
        save_rows(Path(chosen), columns, records)
    except OSError as error:
        messagebox.showerror("Could not save the review table", str(error), parent=parent)
    else:
        status.set(f"Saved {Path(chosen).name}.")


def explain(values):
    return "\n".join(f"{key}  {value}" for key, value in values)


def display_options(options):
    return ", ".join(f"{key}={value}" for key, value in options.items()) or "No option facts recorded"


def choice_value(control):
    return control.get() if control.current() > 0 else None

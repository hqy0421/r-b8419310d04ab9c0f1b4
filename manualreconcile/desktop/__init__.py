"""Run the local ManualReconcile workbench with Tk."""

from pathlib import Path
import tkinter as tk

from .workspace import Workspace


def launch(data_dir: Path, log_path: Path | None = None):
    root = tk.Tk()
    Workspace(root, data_dir, log_path)
    root.mainloop()

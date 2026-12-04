"""Main window for the local catalog and packet desk."""

import tkinter as tk
from tkinter import ttk

from ..assets import SnapshotCatalog
from ..manuals import ManualCatalog
from ..review.collections import Collections
from ..review.worklog import Log
from .catalog_views import CatalogComparison, EditionMatrix
from .citation_view import PacketCitations
from .collection_view import CollectionView
from .intake_view import IntakeView
from .packet_view import PacketView
from .reviews import DecisionView, EvidenceView, ReadinessView
from .scenario_view import ScenarioView
from .sources import HealthView, InventoryView, LibraryView, OptionsView
from .worklog_view import LogView


class Workspace:
    def __init__(self, root, data, log_path=None):
        self.root = root
        self.data = data
        self.snapshots = SnapshotCatalog.load(data / "snapshots.json")
        self.manuals = ManualCatalog.load(data / "manuals.json")
        root.title("ManualReconcile")
        root.geometry("1180x810")
        root.minsize(955, 680)
        style = ttk.Style(root)
        style.configure("Heading.TLabel", font=("Segoe UI", 14, "bold"))
        style.configure("Treeview", rowheight=25)
        style.configure("TNotebook.Tab", padding=(11, 7))
        header = ttk.Frame(root, padding=(14, 10))
        header.pack(fill="x")
        ttk.Label(header, text="ManualReconcile", style="Heading.TLabel").pack(side="left")
        self.location = tk.StringVar(root, value=str(data))
        ttk.Label(header, textvariable=self.location).pack(side="right")
        self.tabs = ttk.Notebook(root)
        self.tabs.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.catalog_tab = self.tab("Manuals")
        self.review_tab = self.tab("Review")
        self.evidence_tab = self.tab("Evidence")
        self.inventory_tab = self.tab("Equipment")
        self.option_tab = self.tab("Options")
        self.readiness_tab = self.tab("Readiness")
        self.verification_tab = self.tab("Packets")
        self.health_tab = self.tab("Catalog checks")
        sandbox = self.tab("Trial")
        self.scenario = ScenarioView(sandbox, self.snapshots, self.manuals, self.show_citation)
        register = self.tab("Notes")
        catalog_tools = self.tab("Catalog tools")
        self.catalog_tools = ttk.Notebook(catalog_tools)
        tools = self.catalog_tools
        self.catalog_tools_tab = catalog_tools
        tools.pack(fill="both", expand=True)
        comparison = ttk.Frame(tools, padding=9)
        coverage = ttk.Frame(tools, padding=9)
        intake = ttk.Frame(tools, padding=9)
        self.comparison_tab = comparison
        tools.add(intake, text="Intake diagnostics")
        tools.add(comparison, text="Candidate comparison")
        tools.add(coverage, text="Edition coverage")
        self.comparison = CatalogComparison(comparison, self.manuals)
        self.intake = IntakeView(intake, self.show_comparison)
        self.edition_matrix = EditionMatrix(coverage, self.snapshots, self.manuals, self.show_citation)
        log = Log(log_path or (data.parent / "var" / "desk.sqlite"), self.snapshots, self.manuals)
        self.worklog = LogView(register, log, self.show_review, self.show_citation)
        group_tab = self.tab("Collections")
        self.collections = CollectionView(group_tab, Collections(log), self.show_review)
        self.library = LibraryView(self.catalog_tab, self.manuals)
        self.decision = DecisionView(self.review_tab, self.snapshots, self.manuals, self.show_evidence, self.show_citation)
        self.evidence = EvidenceView(self.evidence_tab, self.snapshots, self.manuals, self.show_citation)
        self.inventory = InventoryView(self.inventory_tab, self.snapshots)
        self.options = OptionsView(self.option_tab, self.snapshots, self.manuals)
        self.readiness = ReadinessView(self.readiness_tab, self.snapshots, self.manuals, self.show_review)
        verification = ttk.Notebook(self.verification_tab)
        verification.pack(fill="both", expand=True)
        packet_list = ttk.Frame(verification, padding=8)
        citations = ttk.Frame(verification, padding=8)
        verification.add(packet_list, text="File verification")
        verification.add(citations, text="Citation register")
        self.packet = PacketView(packet_list, self.snapshots, self.manuals)
        self.packet_sources = PacketCitations(citations, self.packet, self.snapshots, self.manuals, self.show_citation)
        self.health = HealthView(self.health_tab, self.manuals, self.show_citation)
        self.tabs.select(self.review_tab)

    def tab(self, title):
        frame = ttk.Frame(self.tabs, padding=11)
        self.tabs.add(frame, text=title)
        return frame

    def show_citation(self, identifier):
        self.library.reveal(identifier)
        self.tabs.select(self.catalog_tab)

    def show_evidence(self, snapshot, operation):
        self.evidence.focus_review(snapshot, operation)
        self.tabs.select(self.evidence_tab)

    def show_review(self, snapshot, operation):
        self.decision.check(snapshot, operation)
        self.tabs.select(self.review_tab)

    def show_comparison(self, path):
        self.comparison.load(path)
        self.catalog_tools.select(self.comparison_tab)
        self.tabs.select(self.catalog_tools_tab)

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from manualreconcile.api.reporting import serve
from manualreconcile.assets import SnapshotCatalog
from manualreconcile.manuals import ManualCatalog
from manualreconcile.manuals.intake import check
from manualreconcile.packets import make
from manualreconcile.packets.audit import inspect_packet
from manualreconcile.packets.citations import entries
from manualreconcile.packets.reports import save_document
from manualreconcile.review import LocalProposer
from manualreconcile.review.collections import Collections
from manualreconcile.review.scenarios import preview
from manualreconcile.review.worklog import Log, NoteConflict


DATA = Path(__file__).resolve().parents[1] / "manualreconcile" / "data"


class ReportTests(TestCase):
    def setUp(self):
        self.snapshots = SnapshotCatalog.load(DATA / "snapshots.json")
        self.manuals = ManualCatalog.load(DATA / "manuals.json")

    def test_scenario_and_report_keep_registered_input(self):
        snapshot = self.snapshots.get("mixed-rack")
        previous = snapshot.describe()
        trial = preview(snapshot, "check-calibration", self.manuals, "left", version="2.0.0", serial=1200)
        self.assertEqual(trial.changed["firmware"], "2.0.0")
        self.assertTrue(trial.differences)
        self.assertEqual({row.slot for row in trial.differences}, {"left"})
        report = serve("/reports/inventory", "snapshot=mixed-rack", self.snapshots, self.manuals)
        self.assertEqual(report["summary"]["locations"], 3)
        self.assertEqual(snapshot.describe(), previous)

    def test_manual_intake_reports_independent_record_issues(self):
        with TemporaryDirectory() as directory:
            file = Path(directory) / "manuals.json"
            data = json.loads((DATA / "manuals.json").read_text("utf-8"))
            data[0]["page"] = "old page"
            data[1]["scope"]["min_firmware"] = "bad version"
            data[2]["locator"] = "not a field"
            file.write_text(json.dumps(data),"utf-8")
            result = check(file)
        self.assertFalse(result.valid)
        self.assertEqual({"page", "scope.min_firmware", "locator"} & {row.field for row in result.findings},
                         {"page", "scope.min_firmware", "locator"})

    def test_packet_citation_report_rechecks_verified_snapshot(self):
        packet = make(self.snapshots.get("mixed-rack"), "check-calibration", self.manuals, LocalProposer())
        with TemporaryDirectory() as directory:
            target = Path(directory) / "packet.json"
            save_document(target, packet)
            observed = inspect_packet(target, self.snapshots, self.manuals)
            rows, errors = entries([observed], self.snapshots, self.manuals)
            self.assertFalse(errors)
            self.assertEqual({row.slot for row in rows}, {"left", "right"})
            target.write_text("{}", encoding="utf-8")
            rows, errors = entries([observed], self.snapshots, self.manuals)
            self.assertFalse(rows)
            self.assertEqual(errors[0][0], "packet.json")

    def test_worklog_keeps_independent_collection_and_detects_concurrent_update(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "notes.sqlite"
            log = Log(path,self.snapshots,self.manuals)
            form = {"snapshot":"mixed-rack","operation":"check-calibration","slot":"left",
                    "citation":"","title":"Check early units","topic":"Training note","state":"Open",
                    "owner":"Sam","notes":"Open the correction notice"}
            initial = log.save(form)
            updated = log.save({**form, "state":"Closed"}, initial)
            self.assertEqual(updated.revision, 2)
            with self.assertRaises(NoteConflict):
                log.save(form, initial)
            reopened = Log(path,self.snapshots,self.manuals)
            self.assertEqual(reopened.find(snapshot="mixed-rack")[0], updated)
            group = Collections(log)
            selected = [("mixed-rack","check-calibration"),("mixed-rack","align-dial")]
            saved = group.save("Mixed rack review", "Workshop", "Sam", selected)
            rows, missing, totals = Collections(reopened).evaluate(saved.selected)
            self.assertFalse(missing)
            self.assertEqual(totals["supported"], 1)
            self.assertEqual(totals["unresolved"], 1)


class DesktopTests(TestCase):
    def test_desktop_review_packet_and_citations(self):
        try:
            import tkinter as tk

            root = tk.Tk()
        except ImportError as error:
            self.skipTest(str(error))
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(root.destroy)
        root.withdraw()
        from manualreconcile.desktop.workspace import Workspace

        with TemporaryDirectory() as directory:
            target = Path(directory)
            desk = Workspace(root, DATA, target / "desk.sqlite")
            desk.show_review("mixed-rack", "check-calibration")
            root.update()
            self.assertEqual(desk.decision.current["status"], "supported")
            packet = target / "packet.json"
            with mock.patch("manualreconcile.desktop.reviews.filedialog.asksaveasfilename", return_value=str(packet)):
                desk.decision.export_button.invoke()
            desk.packet.set_files([packet])
            desk.packet_sources.collect()
            self.assertEqual({row.slot for row in desk.packet_sources.rows}, {"left", "right"})
            desk.show_citation(desk.packet_sources.rows[0].source)
            self.assertTrue(desk.library.table.current())
            self.assertEqual(desk.tabs.select(), str(desk.catalog_tab))
            desk.intake.inspect(DATA / "manuals.json")
            self.assertTrue(desk.intake.current.valid)
            desk.show_comparison(DATA / "manuals.json")
            self.assertFalse(desk.comparison.rows)

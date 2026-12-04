import hashlib
import json
from pathlib import Path
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from manualreconcile.api import create_server


DATA = Path(__file__).resolve().parents[1] / "manualreconcile" / "data"
MIXED = {"snapshot": "mixed-rack", "operation": "check-calibration"}


class AlteredQuotes:
    def propose(self, slot, operation, eligible):
        return [{**citation, "quote": "Rewritten quote"} for citation in eligible]


class HttpTest(unittest.TestCase):
    def setUp(self):
        self.server = None
        self.thread = None
        self.addCleanup(self.stop)

    def start(self, proposer=None):
        self.server = create_server("127.0.0.1", 0, DATA, proposer)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        self.thread.start()

    def stop(self):
        if self.server is not None:
            self.server.shutdown()
            self.thread.join()
            self.server.server_close()
            self.server = None

    def request(self, path, body=None):
        target = f"http://127.0.0.1:{self.server.server_port}{path}"
        content = None if body is None else json.dumps(body).encode("utf-8")
        req = Request(target, data=content, headers={"Content-Type": "application/json"})
        try:
            with urlopen(req, timeout=3) as result:
                return result.status, json.load(result)
        except HTTPError as result:
            with result:
                return result.code, json.load(result)

    def test_evidence_distinguishes_same_name_and_mixed_firmware(self):
        self.start()
        code, snapshots = self.request("/snapshots")
        self.assertEqual(200, code)
        modules = [item for snapshot in snapshots["snapshots"] for item in snapshot["components"]
                   if item["name"] == "Prism"]
        self.assertEqual({"M-40", "M-42"}, {item["model"] for item in modules})
        code, response = self.request("/evidence", MIXED)
        self.assertEqual(200, code)
        left, right = [{item["citation"]["id"]: item for item in unit["findings"]}
                       for unit in response["units"]]
        self.assertEqual("applicable", left["m40-early-correction"]["status"])
        self.assertEqual(["corrected_by:m40-early-correction"], left["m40-early"]["reasons"])
        self.assertIn("model_mismatch", left["m42-universal"]["reasons"])
        self.assertIn("firmware_outside_range", right["m40-early-correction"]["reasons"])
        self.assertIn("serial_outside_range", right["m40-early-correction"]["reasons"])
        self.assertEqual("applicable", right["m40-late"]["status"])

    def test_active_conflict_blocks_export_without_merging_slots(self):
        self.start()
        request = {**MIXED, "operation": "align-dial"}
        code, review = self.request("/reviews", request)
        self.assertEqual(200, code)
        self.assertEqual("needs_review", review["status"])
        left, right = review["units"]
        self.assertEqual(["mutually_exclusive:dial-direction"], left["reasons"])
        self.assertEqual([], left["citations"])
        self.assertEqual("supported", right["status"])
        self.assertEqual((409, {"error": "review_required", "review": review}),
                         self.request("/packets", request))

    def test_unknown_option_is_neither_true_nor_false(self):
        self.start()
        request = {"snapshot": "option-unknown", "operation": "fit-insert"}
        code, evidence = self.request("/evidence", request)
        self.assertEqual(200, code)
        first = evidence["units"][0]["findings"][0]
        self.assertEqual(("undetermined", ["unknown_option:carrier"]), (first["status"], first["reasons"]))
        code, review = self.request("/reviews", request)
        self.assertEqual(200, code)
        self.assertIn("conditions_unconfirmed", review["units"][0]["reasons"])

    def test_packet_replays_after_restart_and_rejects_wrong_slot_even_when_rehashed(self):
        self.start()
        code, packet = self.request("/packets", MIXED)
        self.assertEqual(200, code)
        left, right = packet["payload"]["review"]["units"]
        self.assertEqual("m40-early-correction", left["citations"][0]["id"])
        self.assertEqual("m40-late", right["citations"][0]["id"])
        self.stop()
        self.start()
        self.assertEqual((200, {"valid": True}), self.request("/verify", packet))
        left["citations"], right["citations"] = right["citations"], left["citations"]
        self.assertEqual((422, {"valid": False, "reason": "digest_mismatch"}), self.request("/verify", packet))
        data = json.dumps(packet["payload"], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        packet["sha256"] = hashlib.sha256(data.encode("utf-8")).hexdigest()
        self.assertEqual((422, {"valid": False, "reason": "review_mismatch"}), self.request("/verify", packet))

    def test_adapter_cannot_rewrite_original_quote(self):
        self.start(AlteredQuotes())
        code, review = self.request("/reviews", MIXED)
        self.assertEqual(200, code)
        self.assertTrue(all(unit["reasons"] == ["invalid_suggested_citation"] for unit in review["units"]))
        self.assertEqual(409, self.request("/packets", MIXED)[0])

    def test_invalid_request_and_missing_snapshot(self):
        self.start()
        self.assertEqual((400, {"error": "invalid_request"}), self.request("/evidence", {"snapshot": []}))
        self.assertEqual((404, {"error": "unknown_snapshot_or_operation"}),
                         self.request("/evidence", {**MIXED, "snapshot": "absent"}))

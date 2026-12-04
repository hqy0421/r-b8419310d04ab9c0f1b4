"""HTTP entry points for snapshot selection, evidence, review and packet handoff."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import urlsplit

from ..assets import SnapshotCatalog
from ..evidence import collect
from ..manuals import ManualCatalog
from ..packets import PacketBlocked, make, verify
from ..review import LocalProposer, Proposer, review
from .reporting import ROUTES, serve


def create_server(host: str, port: int, data_dir: Path, proposer: Proposer | None = None):
    snapshots = SnapshotCatalog.load(data_dir / "snapshots.json")
    manuals = ManualCatalog.load(data_dir / "manuals.json")
    if proposer is None:
        proposer = LocalProposer()

    class Handler(BaseHTTPRequestHandler):
        def send_json(self, status: int, payload: dict):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            target = urlsplit(self.path)
            path = target.path
            if path in ROUTES:
                try:
                    result = serve(path, target.query, snapshots, manuals)
                except ValueError as error:
                    self.send_json(400, {"error": "invalid_report_filter", "message": str(error)})
                except KeyError:
                    self.send_json(404, {"error": "unknown_report_reference"})
                else:
                    self.send_json(200, result)
            elif path == "/snapshots":
                self.send_json(200, {"snapshots": snapshots.list()})
            elif path == "/operations":
                self.send_json(200, {"operations": manuals.operations()})
            else:
                self.send_json(404, {"error": "not_found"})

        def read_body(self) -> dict:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 1048576:
                raise ValueError("request body must contain 1–1048576 bytes")
            body = json.loads(self.rfile.read(size).decode("utf-8"))
            if not isinstance(body, dict):
                raise ValueError("request body must be an object")
            return body

        def do_POST(self):
            path = urlsplit(self.path).path
            if path not in {"/evidence", "/reviews", "/packets", "/verify"}:
                self.send_json(404, {"error": "not_found"})
                return
            try:
                body = self.read_body()
                if path == "/verify":
                    result = verify(body, snapshots, manuals)
                    self.send_json(200 if result["valid"] else 422, result)
                    return
                snapshot_id, operation = body.get("snapshot"), body.get("operation")
                if not isinstance(snapshot_id, str) or not isinstance(operation, str):
                    raise ValueError("snapshot and operation must be strings")
                snapshot = snapshots.get(snapshot_id)
                if operation not in manuals.operations():
                    raise KeyError(operation)
                if path == "/evidence":
                    units = collect(snapshot, operation, manuals)
                    payload = {"snapshot": snapshot_id, "operation": operation,
                               "units": [unit.describe() for unit in units]}
                elif path == "/reviews":
                    payload = review(snapshot, operation, manuals, proposer)
                else:
                    payload = make(snapshot, operation, manuals, proposer)
                self.send_json(200, payload)
            except KeyError:
                self.send_json(404, {"error": "unknown_snapshot_or_operation"})
            except PacketBlocked as error:
                self.send_json(409, {"error": "review_required", "review": error.outcome})
            except (ValueError, TypeError):
                self.send_json(400, {"error": "invalid_request"})

    return ThreadingHTTPServer((host, port), Handler)

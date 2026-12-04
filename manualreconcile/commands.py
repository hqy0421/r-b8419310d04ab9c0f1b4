"""Run local report and packet checks without opening the desktop."""

from argparse import ArgumentParser
from dataclasses import asdict
import json
from pathlib import Path
import sys

from .api.reporting import serve
from .assets import SnapshotCatalog
from .manuals import ManualCatalog
from .manuals.intake import check
from .packets.audit import audit_directory, audit_summary, inspect_packet
from .packets.reports import save_document
from .review.scenarios import preview, summary


COMMANDS = ("intake", "inventory", "readiness", "packet", "trial")


def parser():
    common = ArgumentParser(add_help=False)
    common.add_argument("--out", type=Path)
    main = ArgumentParser(prog="python -m manualreconcile report")
    sub = main.add_subparsers(dest="command", required=True)
    intake = sub.add_parser("intake", parents=[common], help="list diagnoses for a candidate manual catalog")
    intake.add_argument("file", type=Path)
    inventory = sub.add_parser("inventory", parents=[common])
    inventory.add_argument("--filter", default="")
    readiness = sub.add_parser("readiness", parents=[common])
    readiness.add_argument("--filter", default="")
    packets = sub.add_parser("packet", parents=[common])
    packets.add_argument("path", type=Path)
    trial = sub.add_parser("trial", parents=[common])
    trial.add_argument("snapshot")
    trial.add_argument("operation")
    trial.add_argument("slot")
    trial.add_argument("--firmware")
    trial.add_argument("--serial", type=int)
    trial.add_argument("--option")
    trial.add_argument("--value")
    trial.add_argument("--unknown", action="store_true")
    return main


def emit(value, output):
    if output:
        save_document(output, value)
    else:
        print(json.dumps(value, ensure_ascii=False, indent=2))


def audit(path, snapshots, catalog):
    if path.is_dir():
        results = audit_directory(path, snapshots, catalog)
    else:
        results = (inspect_packet(path, snapshots, catalog),)
    info = audit_summary(results)
    entries = [{**asdict(row), "target": str(row.target)} for row in results]
    return {"files": entries, "summary": info}, int(bool(info["failed"]))


def run(source, argv):
    args = parser().parse_args(argv)
    try:
        if args.command == "intake":
            result = check(args.file)
            emit({"file": str(result.file), "valid": result.valid, "passages": result.entries,
                  "diagnostics": [asdict(row) for row in result.findings]}, args.out)
            return 0 if result.valid else 1

        snapshots = SnapshotCatalog.load(source / "snapshots.json")
        catalog = ManualCatalog.load(source / "manuals.json")
        if args.command == "packet":
            result, code = audit(args.path, snapshots, catalog)
            emit(result, args.out)
            return code

        if args.command == "trial":
            snapshot = snapshots.get(args.snapshot)
            result = preview(snapshot, args.operation, catalog, args.slot, version=args.firmware,
                             serial=args.serial, key=args.option, value=args.value, drop=args.unknown)
            emit({"trial": asdict(result), "slots": summary(result)}, args.out)
        else:
            endpoint = "/reports/operations" if args.command == "readiness" else "/reports/inventory"
            emit(serve(endpoint, args.filter, snapshots, catalog), args.out)
    except (ValueError, KeyError, OSError) as error:
        print(f"ManualReconcile: {error}", file=sys.stderr)
        return 2
    return 0

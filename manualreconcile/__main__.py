"""Run the local HTTP service."""

import argparse
import sys
from pathlib import Path

from .api import create_server


DEFAULT_DATA = Path(__file__).resolve().parent / "data"


def run_report(argv):
    options = argparse.ArgumentParser(add_help=False)
    options.add_argument("--data-dir", type=Path, default=DEFAULT_DATA)
    settings, rest = options.parse_known_args(argv)
    from .commands import run

    return run(settings.data_dir, rest)


def main():
    if sys.argv[1:2] == ["report"]:
        return run_report(sys.argv[2:])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--desktop", action="store_true", help="open the local review desk")
    parser.add_argument("--notes", type=Path, help="path for the desktop review register")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA)
    parser.add_argument("mode", nargs="?", choices=("report",), help="run local checks and reports")
    args, extra = parser.parse_known_args()
    if args.mode == "report":
        return run_report(["--data-dir", str(args.data_dir), *extra])
    if extra:
        parser.error("unrecognized arguments " + " ".join(extra))
    if args.desktop:
        from .desktop import launch

        launch(args.data_dir, args.notes)
        return
    with create_server(args.host, args.port, args.data_dir) as server:
        print(f"ManualReconcile listening on http://{args.host}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == "__main__":
    sys.exit(main())

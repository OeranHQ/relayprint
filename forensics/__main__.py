"""Command-line entry points for acquisition, investigation, and evaluation."""

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .report import text_report
from .store import CaseStore, IntegrityError, MAX_BYTES, investigation

ROOT = Path(__file__).resolve().parent.parent


def read_evidence(path):
    with Path(path).open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Evidence files must be at most 4 MiB.")
    return data


def write_result(value, output):
    if output:
        Path(output).write_text(value, encoding="utf-8")
    else:
        sys.stdout.write(value)


def parser():
    app = argparse.ArgumentParser(prog="python3 -m forensics", description=__doc__)
    app.add_argument("--version", action="version", version=__version__)
    cmd = app.add_subparsers(dest="command", required=True)
    serve = cmd.add_parser("serve", help="Open the local analyst workspace")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--data-dir", default=".forensics")
    serve.add_argument("--no-demo", action="store_true", help="Start without importing starter cases")
    intake = cmd.add_parser("import", help="Preserve an evidence file in the local case library")
    intake.add_argument("input", type=Path)
    intake.add_argument("--format", default="auto")
    intake.add_argument("--data-dir", default=".forensics")
    report = cmd.add_parser("investigate", help="Investigate a file without adding it to the case library")
    report.add_argument("input", type=Path)
    report.add_argument("--format", default="auto", help="Input adapter (auto detects JSON and JSONL)")
    report.add_argument("--profile", choices=[f"P{i}" for i in range(6)], default="P0")
    report.add_argument("--opaque-service", help="Hide one service's internal records")
    report.add_argument("--method", default="constraints",
                        choices=["constraints", "earliest_violation", "last_action", "random", "single_call", "first_failure", "backtrace", "handoff_steps"])
    report.add_argument("--model", help="Installed local Ollama model for model-based investigation")
    report.add_argument("--model-port", type=int, default=11434)
    report.add_argument("--output-format", choices=["txt", "json"], default="txt")
    report.add_argument("-o", "--output", type=Path)
    locate = cmd.add_parser("locate", help="Resolve a visible event to its acquired source record")
    locate.add_argument("input", type=Path)
    locate.add_argument("event_id", help="Event identifier from the selected view")
    locate.add_argument("--format", default="auto")
    locate.add_argument("--profile", choices=[f"P{i}" for i in range(6)], default="P0")
    locate.add_argument("--opaque-service")
    evaluation = cmd.add_parser("evaluate", help="Run the paired development experiment")
    evaluation.add_argument("manifest", nargs="?", type=Path, default=ROOT / "examples/evaluation/manifest.json")
    evaluation.add_argument("-o", "--output", type=Path)
    return app


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "serve":
            from .server import make_server
            if not 0 <= args.port <= 65535:
                raise ValueError("Choose a port between 0 and 65535.")
            with make_server(args.data_dir, args.port, not args.no_demo) as server:
                print(f"Agent Forensics is running at http://127.0.0.1:{server.server_port}", flush=True)
                print(f"Case library: {Path(args.data_dir).resolve()}", flush=True)
                server.serve_forever()
        elif args.command == "import":
            store = CaseStore(args.data_dir)
            print(store.import_bytes(read_evidence(args.input), args.format))
        elif args.command == "investigate":
            from .evidence import normalize
            options = {}
            if args.method in ("single_call", "first_failure", "backtrace", "handoff_steps"):
                if not args.model:
                    raise ValueError("Set --model to the name of an installed local Ollama model.")
                options = {"model": args.model, "port": args.model_port}
            elif args.model:
                raise ValueError("--model requires single_call, first_failure or backtrace.")
            result = investigation(normalize(read_evidence(args.input), format=args.format), args.profile,
                                   args.opaque_service, args.method, **options)
            value = (json.dumps(result, indent=2, ensure_ascii=False) + "\n"
                     if args.output_format == "json" else text_report(result))
            write_result(value, args.output)
            if result["diagnosis"]["status"] == "operational_failure":
                return 2
        elif args.command == "locate":
            from .evidence import normalize, source_map
            original = normalize(read_evidence(args.input), format=args.format)
            mapping = source_map(original, args.profile, args.opaque_service)
            if args.event_id not in mapping:
                raise ValueError("The selected view does not contain that event ID.")
            event = next(e for e in original["events"] if e["id"] == mapping[args.event_id])
            print(json.dumps({"source_sha256": original["source_hash"], "id": event["id"],
                              "source_ref": event["source_ref"], "source_index": event["source_index"]}, indent=2))
        elif args.command == "evaluate":
            from .evaluation import evaluate
            result = evaluate(args.manifest)
            write_result(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n", args.output)
    except KeyboardInterrupt:
        return 0
    except (ValueError, OSError, RuntimeError, IntegrityError, RecursionError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

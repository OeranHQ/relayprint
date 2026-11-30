"""Prepare an offline, two-case Who & When development pilot from a pinned local Git checkout."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

REVISION = "1bcbbd96ba563400cededae6189833b8ea59dcae"
# The smallest source file by byte count in each upstream trace family.
SOURCES = ("Hand-Crafted/24.json", "Algorithm-Generated/47.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--port", type=int, default=11434)
    args = parser.parse_args()
    args.destination.mkdir(mode=0o700, parents=True, exist_ok=False)
    cases = []
    for source in SOURCES:
        raw = subprocess.check_output(["git", "-C", str(args.checkout), "show",
                                      REVISION + ":Who&When/" + source])
        case = json.loads(raw)
        index = int(case["mistake_step"])
        if not 0 <= index < len(case["history"]):
            raise ValueError("A published step is outside the transcript")
        local = source.replace("/", "-")
        (args.destination / local).write_bytes(raw)
        cases.append({"id": local[:-5], "group": str(case["question_ID"]), "path": local,
                      "sha256": hashlib.sha256(raw).hexdigest(), "format": "who_when",
                      "gold": {"agent": case["mistake_agent"], "event_id": "turn-" + str(index)}})
    manifest = {"schema_version": 1, "dataset_revision": REVISION, "experiment_id": "who-when-short-pilot-v1",
                "purpose": "Exploratory local-model integration on the smallest example per input family",
                "profiles": ["P0", "P3"], "methods": ["constraints", {"name": "local_qwen", "method": "single_call",
                "options": {"model": "qwen3:8b", "port": args.port, "timeout": 120}}],
                "comparisons": [{"left": ["P0", "local_qwen"], "right": ["P3", "local_qwen"]}],
                "bootstrap": {"seed": 2401, "samples": 2000}, "record_timing": True, "cases": cases}
    out = args.destination / "manifest.json"
    out.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()

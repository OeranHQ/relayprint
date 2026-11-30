"""Summarize a completed first-failure run against its local evaluator manifest."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from statistics import median


def summarize(manifest, result):
    raw = manifest.read_bytes()
    setup, report = json.loads(raw), json.loads(result.read_bytes())
    if report["manifest_sha256"] != hashlib.sha256(raw).hexdigest():
        raise ValueError("Report and manifest do not match.")
    cases = {c["id"]: c for c in setup["cases"]}
    methods = list(report["design"]["methods"])
    rows = report["results"]
    expected = {(case, method) for case in cases for method in methods}
    if (set(report["design"]["profiles"]) != {"P0"} or len(rows) != len(expected)
            or {(r["case"], r["method"]) for r in rows} != expected):
        raise ValueError("The report does not cover all requested case/method pairs.")
    summary = []
    for stratum in ("all", "long", "medium", "short_within"):
        for method in methods:
            group = [r for r in rows if r["method"] == method and
                     (stratum == "all" or cases[r["case"]]["stratum"] == stratum)]
            offsets = []
            for r in group:
                if r["answered"]:
                    predicted = int(r["candidate"]["event_id"].removeprefix("turn-"))
                    labelled = int(cases[r["case"]]["gold"]["event_id"].removeprefix("turn-"))
                    offsets.append(predicted - labelled)
            summary.append({"stratum": stratum, "method": method, "tasks": len(group),
                "agent_matches": sum(r["agent_match"] for r in group),
                "step_matches": sum(r["event_match"] for r in group),
                "joint_exact": sum(r["exact_match"] for r in group),
                "origins_named": len(offsets), "median_absolute_step_error_when_named":
                    median(abs(d) for d in offsets) if offsets else None,
                "earlier_exact_later_when_named": [sum(d<0 for d in offsets), offsets.count(0), sum(d>0 for d in offsets)],
                "failures": dict(Counter(r["failure_type"] for r in group if r["failure_type"])),
                "model_calls": sum(r["usage"].get("model_calls", 0) for r in group),
                "statuses": dict(Counter(r["status"] for r in group))})
    return {"experiment_id": report["experiment_id"], "manifest_sha256": report["manifest_sha256"],
            "summary": summary}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("result", type=Path)
    args = parser.parse_args()
    print(json.dumps(summarize(args.manifest, args.result), indent=2))

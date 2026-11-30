"""Compare the two frozen methods on the exact same long Who & When tasks."""

import argparse
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import median

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from forensics.evaluation import _paired_scores


def compare(split, private_dir, prior, revised):
    lock = json.loads(split.read_bytes())
    cases = {c["id"]: c for c in lock["cases"]}
    if len({c["group"] for c in cases.values()}) != len(cases):
        raise ValueError("Repeated task group")
    all_rows = {}
    summaries = {}
    gold = {}
    previous, current = tuple(lock["manifest_sha256"])
    for method, path in ((previous, prior), (current, revised)):
        record = json.loads(path.read_bytes())
        manifest = (private_dir / (method + ".json")).read_bytes()
        digest = sha256(manifest).hexdigest()
        if digest != record["manifest_sha256"] or digest != lock["manifest_sha256"][method]:
            raise ValueError("Manifest hash mismatch")
        source_cases = json.loads(manifest)["cases"]
        rows = {r["case"]: r for r in record["results"]}
        if len(record["results"]) != len(cases) or set(rows) != set(cases):
            raise ValueError("Incomplete or duplicate result rows")
        for case in source_cases:
            row = rows[case["id"]]
            if row["method"] != method or row["profile"] != "P0" or row["group"] != case["group"]:
                raise ValueError("Unpaired condition")
            if row["group"] != cases[case["id"]]["group"] or case["sha256"] != cases[case["id"]]["sha256"]:
                raise ValueError("Source changed")
            if case["id"] in gold and case["gold"] != gold[case["id"]]:
                raise ValueError("Label disagreement between paired manifests")
            gold[case["id"]] = case["gold"]
        all_rows[method] = rows
        summaries[method] = {}
        for band in ("all", "20-49", "50+"):
            subset = [r for k, r in rows.items() if band == "all" or cases[k]["band"] == band]
            offsets = [
                int(r["candidate"]["event_id"][5:]) - int(gold[r["case"]]["event_id"][5:])
                for r in subset
                if r["answered"]
            ]
            summaries[method][band] = {
                "tasks": len(subset),
                "named": len(offsets),
                "agent_matches": sum(r["agent_match"] for r in subset),
                "exact_steps": sum(r["event_match"] for r in subset),
                "joint_exact": sum(r["exact_match"] for r in subset),
                "earlier": sum(o < 0 for o in offsets),
                "later": sum(o > 0 for o in offsets),
                "median_absolute_distance_when_named": median(map(abs, offsets)) if offsets else None,
                "statuses": dict(Counter(r["status"] for r in subset)),
                "failures": dict(Counter(r["failure_type"] for r in subset if r["failure_type"])),
                "calls": sum(r["usage"].get("model_calls", 0) for r in subset),
                "input_tokens_reported": sum(r["usage"].get("input_tokens") or 0 for r in subset),
                "output_tokens_reported": sum(r["usage"].get("output_tokens") or 0 for r in subset),
            }
    pairs = [(all_rows[current][k], all_rows[previous][k]) for k in cases]
    if any(a["view_hash"] != b["view_hash"] for a, b in pairs):
        raise ValueError("Evidence view mismatch")
    selection = {}
    if current == "handoff_steps":
        for left, right in pairs:
            for field in ("backward_path", "focus_handoff"):
                if left["usage"].get(field) != right["usage"].get(field):
                    raise ValueError("Different retrieval decisions in paired comparison")
        scoped = [(a,b) for a,b in pairs if gold[a["case"]]["event_id"] in a["usage"].get("focus_handoff", [])]
        selection = {"selected_handoffs": sum(bool(a["usage"].get("focus_handoff")) for a,b in pairs),
                     "correct_handoffs": len(scoped),
                     "prior_exact_within_correct_handoffs": sum(b["exact_match"] for a,b in scoped),
                     "revised_exact_within_correct_handoffs": sum(a["exact_match"] for a,b in scoped)}
    return {
        **selection,
        "experiment": lock["experiment_id"],
        "summary": summaries,
        "joint_exact_delta": _paired_scores(pairs, {"seed": 2401, "samples": 2000}),
        "revised_only_exact": sum(a["exact_match"] and not b["exact_match"] for a, b in pairs),
        "prior_only_exact": sum(b["exact_match"] and not a["exact_match"] for a, b in pairs),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("split", "private_dir", "prior", "revised"):
        p.add_argument(name, type=Path)
    opts = p.parse_args()
    print(json.dumps(compare(opts.split, opts.private_dir, opts.prior, opts.revised), indent=2))

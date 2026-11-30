"""Replay only original screening windows covering the six published decisive steps.

This is a labelled development diagnostic. Only the evaluator uses the label to choose
the windows. The original screening prompt and local model configuration are unchanged.
"""

import argparse
import json
import time
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from forensics import evidence, first_failure as baseline, model


def audit(manifest_path, previous_results, port):
    setup = json.loads(manifest_path.read_bytes())
    old = {(r["case"], r["method"]): r for r in json.loads(previous_results.read_bytes())["results"]}
    rows = []
    metadata = model._request(port, "/api/show", {"model": "qwen3:8b"}, time.monotonic() + 120)
    if (
        not (metadata.get("model_info") or {}).get("general.architecture")
        or metadata.get("remote_model")
        or metadata.get("remote_host")
    ):
        raise ValueError("Local model weights required")
    for case in setup["cases"]:
        result = old[case["id"], "revised"]
        if case["stratum"] != "long" or not result["answered"] or result["agent_match"]:
            continue
        package = manifest_path.parent / case["path"]
        view = evidence.build_view(evidence.normalize(package.read_bytes()), "P0")
        if view["view_hash"] != result["view_hash"]:
            raise ValueError("The selected view differs from the prior experiment")
        events = view["events"]
        gold = next(i for i, e in enumerate(events) if e["id"] == case["gold"]["event_id"])
        allowed = {i for i, e in enumerate(events) if baseline._eligible(e)}
        last = events[-1]
        context = {
            "closing_record_excerpt": baseline._brief(last["data"].get("text", last.get("status")), 550)
        }
        usage = {"model_calls": 0, "input_tokens": 0, "output_tokens": 0, "input_bytes": 0}
        scans = []
        for start in range(0, len(events), baseline.STRIDE):
            indices = range(start, min(start + baseline.WINDOW, len(events)))
            if gold in indices:
                eligible = sorted(allowed.intersection(indices))
                messages, _ = baseline._pack(view, indices, baseline.SCREEN, context, 850)
                schema = baseline._object(
                    {
                        "turns": {
                            "type": "array",
                            "maxItems": 2,
                            "items": {"type": "integer", "enum": eligible},
                        }
                    }
                )
                answer = baseline._call(port, "qwen3:8b", 120, messages, schema, usage)
                choices = answer["turns"]
                if (
                    not isinstance(choices, list)
                    or len(choices) > 2
                    or any(type(i) is not int or i not in eligible for i in choices)
                ):
                    raise ValueError("Invalid screening replay")
                scans.append({"start": start, "stop": indices.stop, "selected": choices})
            if indices.stop == len(events):
                break
        rows.append(
            {
                "case": case["id"],
                "gold": case["gold"],
                "prediction": result["candidate"],
                "view_hash": view["view_hash"],
                "eligible": gold in allowed,
                "gold_nominated_on_replay": any(gold in scan["selected"] for scan in scans),
                "windows": scans,
                "usage": usage,
            }
        )
    return {
        "replayed_conditions": len(rows),
        "screen_sha256": model._digest(baseline.SCREEN),
        "model_metadata_sha256": model._digest(metadata),
        "rows": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("previous_results", type=Path)
    parser.add_argument("--port", default=11434, type=int)
    opts = parser.parse_args()
    print(json.dumps(audit(opts.manifest, opts.previous_results, opts.port), indent=2))

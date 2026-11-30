"""Controlled local test: supply a label-containing exchange, withhold its correct member."""
import argparse
import json
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from forensics import backtrace, diagnosis, evidence


def compare(manifest_path):
    manifest = json.loads(manifest_path.read_bytes())
    options = manifest["methods"][0]["options"]
    rows = []
    ask = backtrace._ask
    for case in manifest["cases"]:
        raw = (manifest_path.parent / case["path"]).read_bytes()
        view = evidence.build_view(evidence.normalize(raw), "P0")
        events = view["events"]
        target = case["gold"]["event_id"]
        groups = [g for g in backtrace._exchanges(events) if target in {events[i]["id"] for i in g}]
        if not groups:
            rows.append({"case": case["id"], "eligible": False})
            continue
        group = groups[0]
        def supply(port, model, timeout, messages, fields, usage):
            if "symptom" in fields:
                return {"symptom": fields["symptom"]["enum"][-1], "gap": "Check the task requirement against the visible exchange.", "checkpoints": []}
            if "parent" in fields:
                return {"parent": "stop", "transfer": "Supplied exchange."}
            return ask(port, model, timeout, messages, fields, usage)
        row = {"case": case["id"], "eligible": True, "group": group, "gold": case["gold"]}
        with patch.object(backtrace, "_ask", side_effect=supply), patch.object(backtrace, "_handoff_focus", return_value=(set(group), "")):
            for method in ("backtrace", "handoff_steps"):
                d = diagnosis.investigate(view, method, **options)
                finding = next(iter(d["findings"]), {})
                row[method] = {"status": d["status"], "turn": finding.get("event_id"), "agent": finding.get("agent"),
                               "exact": finding.get("event_id") == target and finding.get("agent") == case["gold"]["agent"]}
        rows.append(row)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(compare(args.manifest), indent=2) + "\n")

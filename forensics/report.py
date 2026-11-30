"""Readable, offline text export of a selected evidence view."""

import json


def humanize(value):
    return str(value).replace("_", " ").strip()


def text_report(package):
    view, result = package["view"], package["diagnosis"]
    lines = [view["title"], "=" * len(view["title"]),
             f'Run {view["run_id"]} | {view["profile"]} | {len(view["events"])} visible events',
             f'Method: {result["method"]}', f'Status: {humanize(result["status"])}',
             f'Confidence: {humanize(result.get("confidence_status", "not_calibrated"))}',
             f'View SHA-256: {view["view_hash"]}', f'Analysis ID: {package["analysis_id"]}',
             "", "Task contract", json.dumps(view["contract"], ensure_ascii=False), "", "Findings"]
    for finding in result["findings"]:
        lines.extend([f'[{humanize(finding["role"])}] {finding["title"]}', finding["detail"]])
        for item in finding["evidence"]:
            span = f'[{item["start"]}:{item["end"]}]' if "start" in item else ""
            lines.append(f'  {item["event_id"]} | {item["field"]}{span} = {json.dumps(item["value"], ensure_ascii=False)}')
        lines.append("")
    if not result["findings"]:
        lines.append("No supported finding in this view.")
    for key, label in (("alternatives", "Alternative explanations"), ("missing_evidence", "Evidence to request"),
                       ("abstain_from", "Attribution limits")):
        if result.get(key):
            lines.extend(["", label] + ["- " + str(item) for item in result[key]])
    if result.get("error"):
        lines.extend(["", "Investigation error", str(result["error"])])
    lines.extend(["", "Timeline in source order"])
    for event in view["events"]:
        lines.append(f'{event["id"]} | {event.get("agent") or "Unknown actor"} | {event["kind"]} | {event["source_ref"]}')
        lines.append("  " + json.dumps(event["data"], ensure_ascii=False, sort_keys=True))
    lines.extend(["", "Observed links"])
    for edge in view["edges"]:
        lines.append(f'{edge["source"]} -> {edge["target"]} ({edge["relation"]}; {edge["basis"]})')
    if view["diagnostics"]:
        lines.extend(["", "View diagnostics"] + ["- " + str(msg) for msg in view["diagnostics"]])
    lines.extend(["", "Human review"])
    for review in package["reviews"]:
        lines.append(f'{review["created"]} | {review["author"] or "Local reviewer"} | {review["decision"]}')
        lines.append(review["note"])
    if not package["reviews"]:
        lines.append("Pending review.")
    return "\n".join(lines) + "\n"

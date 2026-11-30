"""Deterministic local evidence adapters, logging profiles and observed links."""

import hashlib
import json
import re
from collections import Counter, defaultdict
from graphlib import CycleError, TopologicalSorter


MAX_BYTES = 4 * 1024 * 1024
MAX_EVENTS = 2000
MAX_DEPENDENCIES = 32
PROFILES = ("P0", "P1", "P2", "P3", "P4", "P5")
ADAPTER_VERSION = "1"
VIEW_VERSION = "1"
KINDS = {
    "task", "lookup_request", "lookup_result", "message", "approval", "write",
    "final", "context", "tool_call", "tool_result", "error", "event",
}
BOUNDARY = {"task", "final"}
TOOLS = {"lookup_request", "lookup_result", "write", "tool_call", "tool_result"}
CALLS = {"lookup_request", "tool_call"}
RESULTS = {"lookup_result", "tool_result"}
CONTRACT_FIELDS = {"objective", "target_entity", "requires_approval", "policy_version"}
DATA_FIELDS = {
    "entity", "text", "approval_ref", "decision", "action", "artifact_ref",
    "version", "required_version", "policy_version", "requires_approval", "role",
}
POLICY_FIELDS = {"requires_approval", "decision", "policy_version"}
CONTENT_STATES = {"unknown", "redacted", "inaccessible", "truncated", "not_collected", "contradictory"}
KNOWN_STATUSES = {
    "success", "ok", "succeeded", "applied", "failed", "error", "failure", "denied",
    "rejected", "pending", "unknown", "cancelled", "completed", "timeout", "attempted",
}


class EvidenceError(ValueError):
    """A local file cannot be interpreted unambiguously under its adapter."""


def _digest(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    return hashlib.sha256(encoded).hexdigest()


def _unique_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise EvidenceError("Duplicate object key in source JSON.")
        obj[key] = value
    return obj


def _reject_number(_value):
    raise EvidenceError("Non-finite numbers are invalid JSON.")


def _load(text):
    try:
        return json.loads(text, object_pairs_hook=_unique_keys, parse_constant=_reject_number)
    except RecursionError as exc:
        raise EvidenceError("JSON nesting exceeds the parser limit.") from exc


def _object(value, location):
    if not isinstance(value, dict):
        raise EvidenceError(f"{location} must be a JSON object.")
    return value


def _string(value, location, max_length=None, nonempty=False):
    if not isinstance(value, str):
        raise EvidenceError(f"{location} must be a string.")
    if max_length and len(value) > max_length:
        raise EvidenceError(f"{location} exceeds {max_length} characters.")
    if nonempty and (not value.strip() or any(ord(char) < 32 for char in value)):
        raise EvidenceError(f"{location} must be a nonempty single-line identifier.")
    if any(0xD800 <= ord(char) <= 0xDFFF for char in value):
        raise EvidenceError(f"{location} contains invalid Unicode.")
    return value


def _identifier(value, location):
    return _string(value, location, 256, nonempty=True)


def _fields(obj, selected, location):
    result = {}
    for key in sorted(selected.intersection(obj)):
        value = obj[key]
        if value is None:
            continue
        if key == "requires_approval":
            if type(value) is not bool:
                raise EvidenceError(f"{location}.{key} must be a boolean.")
        elif key in {"version", "required_version", "policy_version"} and type(value) is int:
            pass
        else:
            _string(value, f"{location}.{key}")
        result[key] = value
    return result


def _event(row, index, ref):
    row = _object(row, ref)
    event_id = _identifier(row.get("id"), f"{ref}.id")
    kind = _identifier(row.get("kind"), f"{ref}.kind")
    if kind not in KINDS:
        raise EvidenceError(f"{ref}.kind is unsupported. See docs/input.md for accepted kinds.")
    data = _object(row.get("data", {}), f"{ref}.data")
    event = {
        "id": event_id, "kind": kind, "agent": None, "data": _fields(data, DATA_FIELDS, f"{ref}.data"),
        "source_index": index, "source_ref": ref,
    }
    for key in ("agent", "service", "status", "timestamp", "call_id", "retry_of"):
        if row.get(key) is not None:
            event[key] = _identifier(row[key], f"{ref}.{key}")
    deps = row.get("depends_on", [])
    if not isinstance(deps, list) or len(deps) > MAX_DEPENDENCIES:
        raise EvidenceError(f"{ref}.depends_on must be an array of at most {MAX_DEPENDENCIES} event IDs.")
    event["depends_on"] = list(dict.fromkeys(_identifier(x, f"{ref}.depends_on") for x in deps))
    if "content_state" in row:
        state = _identifier(row["content_state"], f"{ref}.content_state")
        if state not in CONTENT_STATES and state != "observed":
            raise EvidenceError(f"{ref}.content_state is unsupported.")
        if state == "observed" and not event["data"]:
            raise EvidenceError(f"{ref} marks empty content as observed.")
        if state in {"redacted", "inaccessible", "not_collected"} and event["data"]:
            raise EvidenceError(f"{ref} supplies data alongside an unavailable content state.")
        event["content_state"] = state
    else:
        event["content_state"] = "observed" if event["data"] else "unknown"
    return event


def _jsonl(text):
    rows = []
    header = {}
    seen = False
    for number, line in enumerate(text.split("\n"), 1):
        if not line.strip():
            continue
        try:
            row = _object(_load(line), f"Line {number}")
        except json.JSONDecodeError as exc:
            raise EvidenceError(f"Invalid JSON on line {number} at column {exc.colno}.") from exc
        if not seen and "kind" not in row and row.keys() & {"run_id", "title", "contract"}:
            header = row
        else:
            rows.append((row, f"line:{number}"))
        seen = True
        if len(rows) > MAX_EVENTS:
            raise EvidenceError(f"A case may contain at most {MAX_EVENTS} events.")
    return header, rows


def _who_event(row, index, ref):
    row = _object(row, ref)
    role = row.get("role")
    if role is not None:
        role = _identifier(role, f"{ref}.role")
    name = row.get("name")
    if name is not None:
        name = _identifier(name, f"{ref}.name")
    # Hand-crafted files use annotated speaker roles, generated files have names.
    decorated = re.fullmatch(r"(.+?)\s+\((thought|termination condition|->\s*[^()]+)\)", role or "", re.I)
    agent = name or (decorated[1] if decorated else role)
    kind = "message"
    if decorated and decorated[2].lower() in {"thought", "termination condition"}:
        kind = "context"
    elif index == 0 and (agent or "").lower() in {"user", "human", "user_proxy"}:
        kind = "task"
    data = {}
    if row.get("content") is not None:
        data["text"] = _string(row["content"], f"{ref}.content")
    if role:
        data["role"] = role
    return _event({"id": f"turn-{index}", "kind": kind, "agent": agent, "data": data}, index, ref)


def _rows(value, name):
    if not isinstance(value, list) or not value:
        raise EvidenceError(f"{name} must be a nonempty array.")
    if len(value) > MAX_EVENTS:
        raise EvidenceError(f"A case may contain at most {MAX_EVENTS} events.")
    return [(row, f"#/{name}/{i}") for i, row in enumerate(value)]


def normalize(raw, format="auto"):
    """Parse one artifact. The raw checksum addresses the exact submitted bytes."""
    if not isinstance(raw, bytes) or not raw or len(raw) > MAX_BYTES:
        raise EvidenceError(f"Supply a nonempty UTF-8 file of at most {MAX_BYTES} bytes.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise EvidenceError("File must contain UTF-8 text.") from exc
    aliases = {"json": "native", "who-when": "who_when", "whowhen": "who_when", "who_and_when": "who_when"}
    format = aliases.get(format, format)
    if format not in ("auto", "jsonl", "native", "who_when"):
        raise EvidenceError("Unknown format. Choose auto, native, jsonl or who_when.")
    artifact_hash = hashlib.sha256(raw).hexdigest()
    if format != "jsonl":
        try:
            package = _object(_load(text), "Document")
        except json.JSONDecodeError as exc:
            if format != "auto" or exc.msg != "Extra data":
                raise EvidenceError(f"Invalid JSON at line {exc.lineno}, column {exc.colno}.") from exc
            format = "jsonl"
        else:
            if format == "auto":
                if "events" in package and "history" in package:
                    raise EvidenceError("Ambiguous package. Choose the native or who_when adapter.")
                format = "who_when" if "history" in package else "native"
                if "kind" in package and "events" not in package:
                    format = "jsonl"
    if format == "jsonl":
        package, rows = _jsonl(text)
        if not rows:
            raise EvidenceError("JSONL must include at least one event.")
    else:
        rows = _rows(package.get("history" if format == "who_when" else "events"),
                     "history" if format == "who_when" else "events")

    if format == "who_when":
        contract = _fields({"objective": package.get("question")}, CONTRACT_FIELDS, "contract")
        events = [_who_event(row, i, ref) for i, (row, ref) in enumerate(rows)]
        run = package.get("question_ID")
        if type(run) is int:
            run = str(run)
        title = "Who & When trace"
    else:
        contract = _fields(_object(package.get("contract", {}), "contract"), CONTRACT_FIELDS, "contract")
        events = [_event(row, i, ref) for i, (row, ref) in enumerate(rows)]
        run = package.get("run_id")
        title = package.get("title")
    if len({e["id"] for e in events}) != len(events):
        raise EvidenceError("Duplicate event IDs prevent unambiguous references.")
    run = _identifier(run, "run_id") if run is not None else "run-" + artifact_hash[:16]
    title = _string(title, "title", 512) if title is not None else run
    diagnostics = [f"Imported {len(events)} source events using the {format} adapter."]
    if not contract:
        diagnostics.append("No recognized task contract fields were supplied.")
    if any(not e["agent"] for e in events):
        diagnostics.append("One or more events have an unknown actor.")
    if format == "who_when":
        diagnostics.append("History indexes start at zero. Dataset annotations are excluded.")
    else:
        event_keys = {"id", "kind", "agent", "service", "status", "timestamp", "call_id", "retry_of",
                      "depends_on", "data", "content_state"}
        ignored = (len(package.keys() - {"run_id", "title", "contract", "events"})
                   + len(package.get("contract", {}).keys() - CONTRACT_FIELDS))
        for row, _ in rows:
            ignored += len(row.keys() - event_keys) + len(row.get("data", {}).keys() - DATA_FIELDS)
        if ignored:
            diagnostics.append(f"Excluded {ignored} unrecognized field occurrences from the import.")
    normalized = {
        "run_id": run, "title": title, "contract": contract, "events": events,
        "source_hash": artifact_hash, "adapter": f"{format}.v{ADAPTER_VERSION}", "diagnostics": diagnostics,
    }
    normalized["normalized_hash"] = _digest(normalized)
    return normalized


def _scenario(normalized, profile, opaque_service):
    if profile not in PROFILES:
        raise EvidenceError("Unknown profile. Choose P0 through P5.")
    events = normalized["events"]
    if opaque_service is not None:
        _identifier(opaque_service, "opaque_service")
        if not any(e.get("service") == opaque_service for e in events):
            raise EvidenceError("The selected service does not occur in this case.")
        events = [e for e in events if e.get("service") != opaque_service]
    return events


def _retained(events, profile):
    return [e for e in events if e["kind"] in BOUNDARY] if profile == "P1" else events


def _source_map(events, profile, opaque_service):
    if profile in {"P1", "P5"} or opaque_service:
        return {f"ev-{i+1:04}": e["id"] for i, e in enumerate(events)}
    return {e["id"]: e["id"] for e in events}


def source_map(normalized, profile="P0", opaque_service=None):
    """Trusted-side correspondence from view IDs to normalized source IDs."""
    retained = _retained(_scenario(normalized, profile, opaque_service), profile)
    return _source_map(retained, profile, opaque_service)


def profile_eligibility(normalized, profile, opaque_service=None):
    events = _scenario(normalized, profile, opaque_service)
    if profile == "P1":
        return bool(normalized["contract"].get("objective") or any(e["kind"] in BOUNDARY for e in events))
    if profile == "P2":
        return any(e["kind"] not in BOUNDARY for e in events)
    if profile == "P3":
        return any(e["kind"] == "message" and e["data"].keys() - POLICY_FIELDS - {"role"} for e in events)
    if profile == "P4":
        return any(e["kind"] in TOOLS and e["data"].keys() - POLICY_FIELDS for e in events)
    return bool(events)


def _payload(event, profile):
    if profile in {"P0", "P5"}:
        return dict(event["data"]), event["content_state"]
    kind = event["kind"]
    if kind in BOUNDARY or (profile in {"P3", "P4"} and kind == "message") or (profile == "P4" and kind in TOOLS):
        data = {k: v for k, v in event["data"].items() if k not in POLICY_FIELDS}
        if data or not event["data"]:
            return data, event["content_state"]
        return data, "withheld_by_profile"
    return {}, "withheld_by_profile"


class _Aliases:
    def __init__(self):
        self.by_type = defaultdict(dict)

    def get(self, family, value):
        aliases = self.by_type[family]
        if value not in aliases:
            aliases[value] = f"{family}-{len(aliases) + 1:03}"
        return aliases[value]


def _minimize(data, aliases):
    # Only enumerated decisions and typed joins survive. Arbitrary strings are prose.
    result = {}
    for key, value in data.items():
        if key == "requires_approval" or (key == "decision" and value in {"approved", "denied", "rejected"}):
            result[key] = value
        elif key == "approval_ref":
            result[key] = value  # Already translated to a visible event ID.
        elif key in {"entity", "target_entity", "artifact_ref", "version", "required_version", "policy_version"}:
            family = {"target_entity": "entity", "artifact_ref": "artifact", "required_version": "version",
                      "policy_version": "policy"}.get(key, key)
            result[key] = aliases.get(family, value)
    return result


def _observed_graph(events):
    ids = {e["id"] for e in events}
    links = set()
    call_requests, call_results = defaultdict(list), defaultdict(list)
    diagnostics = []
    for event in events:
        target = event["id"]
        for source in event["depends_on"]:
            if source in ids:
                links.add((source, target, "depends_on"))
        if event.get("retry_of") in ids:
            links.add((event["retry_of"], target, "retry_of"))
        call_id = event.get("call_id")
        if call_id and event["kind"] in CALLS:
            call_requests[call_id].append(target)
        if call_id and event["kind"] in RESULTS:
            call_results[call_id].append(target)
    for call_id, results in call_results.items():
        requests = call_requests.get(call_id, [])
        if len(requests) == len(results) == 1:
            links.add((requests[0], results[0], "call_result"))
        else:
            diagnostics.append(f"{results[0]} has no unique visible request/result pair.")
    edges = [{"source": source, "target": target, "relation": relation, "basis": "observed",
              "evidence_refs": [source, target]} for source, target, relation in sorted(links)]
    graph = TopologicalSorter()
    for edge in edges:
        graph.add(edge["target"], edge["source"])
    try:
        graph.prepare()
    except CycleError as exc:
        cycle = " → ".join(exc.args[1])
        diagnostics.append(f"Visible dependencies contain a cycle ({cycle}). Ordering is inconsistent.")
    return edges, diagnostics


def build_view(normalized, profile="P0", opaque_service=None):
    """Apply one presentation policy, then derive links solely from retained fields."""
    retained = _retained(_scenario(normalized, profile, opaque_service), profile)
    to_source = _source_map(retained, profile, opaque_service)
    to_visible = {src: visible for visible, src in to_source.items()}
    transformed = profile in {"P1", "P5"} or opaque_service is not None
    aliases = _Aliases()
    contract = dict(normalized["contract"])
    if profile not in {"P0", "P5"}:
        contract = {k: v for k, v in contract.items() if k in {"objective", "target_entity"}}
    if profile == "P5":
        contract = _minimize(contract, aliases)
    events = []
    unresolved = Counter()
    for i, original in enumerate(retained):
        data, state = _payload(original, profile)
        visible_id = to_visible[original["id"]]
        event = {
            "id": visible_id, "kind": original["kind"], "agent": original["agent"],
            "data": data, "content_state": state,
            "source_index": i if transformed else original["source_index"],
            "source_ref": f"view#/events/{i}" if transformed else original["source_ref"],
            "depends_on": [],
        }
        if profile != "P1":
            event["depends_on"] = [to_visible[dep] for dep in original["depends_on"] if dep in to_visible]
            for key in ("service", "status", "timestamp", "call_id"):
                if key in original:
                    event[key] = original[key]
            if original.get("retry_of") in to_visible:
                event["retry_of"] = to_visible[original["retry_of"]]
            if not opaque_service:
                missing = [dep for dep in original["depends_on"] if dep not in to_visible]
                if "retry_of" in original and original["retry_of"] not in to_visible:
                    missing.append(original["retry_of"])
                if missing:
                    unresolved[visible_id] = len(missing)
        elif "status" in original:
            event["status"] = original["status"]
        if "approval_ref" in data and transformed:
            if data["approval_ref"] in to_visible:
                data["approval_ref"] = to_visible[data["approval_ref"]]
            else:
                del data["approval_ref"]
        if profile == "P5":
            minimized = _minimize(data, aliases)
            if state == "observed" and data.keys() - minimized.keys():
                event["content_state"] = "minimized"
            event["data"] = minimized
            for key, family in (("agent", "actor"), ("service", "service"), ("call_id", "call")):
                if event.get(key):
                    event[key] = aliases.get(family, event[key])
            event.pop("timestamp", None)
            if event.get("status") and event["status"] not in KNOWN_STATUSES:
                event["status"] = "unknown"
        events.append(event)
    edges, diagnostics = _observed_graph(events)
    diagnostics.extend(f"{eid} has {count} unresolved relationship reference(s)." for eid, count in unresolved.items())
    if not events:
        diagnostics.append("No events are visible under this selection.")
    if opaque_service:
        diagnostics.append("Records emitted by the selected service are opaque. Its internal sequence is unknown.")
    private_descriptor = opaque_service is not None or profile == "P5"
    view = {
        "run_id": "case-001" if private_descriptor else normalized["run_id"],
        "title": "Minimized case" if profile == "P5" else ("Service boundary case" if opaque_service else normalized["title"]),
        "profile": profile, "opaque_service": ("withheld service" if profile == "P5" and opaque_service else opaque_service),
        "contract": contract, "events": events, "edges": edges, "diagnostics": diagnostics,
        "source_hash": normalized["source_hash"], "adapter": normalized["adapter"], "view_version": VIEW_VERSION,
    }
    view["view_hash"] = _digest(view)
    return view

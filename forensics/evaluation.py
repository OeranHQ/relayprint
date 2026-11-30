"""Paired, source-mapped scoring. This module alone reads the evaluation labels."""
import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from platform import python_version

from . import diagnosis, evidence


SCHEMA_VERSION = 1
PROFILES = {"P0", "P1", "P2", "P3", "P4", "P5"}
METHODS = {"constraints", "last_action", "earliest_violation", "random", "single_call", "first_failure", "backtrace", "handoff_steps"}
STATUSES = {"supported_attribution", "partial_attribution", "insufficient_evidence",
            "no_failure_supported", "operational_failure"}
ATTRIBUTIONS = {"supported_attribution", "partial_attribution"}


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _json_size(obj):
    return len(json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _required_string(obj, key):
    if not isinstance(obj, dict):
        raise ValueError(f"Expected a manifest object containing {key}")
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Manifest requires a nonempty string for {key}")
    return value


def _conditions(manifest, field):
    options = {}
    for item in manifest[field]:
        key = "profile" if field == "profiles" else "method"
        spec = {key: item, "name": item} if isinstance(item, str) else item
        name = _required_string(spec, "name")
        value = _required_string(spec, key)
        if value not in (PROFILES if field == "profiles" else METHODS):
            raise ValueError(f"Unknown {key} {value!r}")
        if name in options:
            raise ValueError(f"Duplicate {key} condition name {name!r}")
        if key == "profile":
            service = spec.get("opaque_service")
            if service is not None and (not isinstance(service, str) or not service):
                raise ValueError("opaque_service must be a nonempty name")
            options[name] = {"profile": value, "opaque_service": service}
        else:
            config = spec.get("options", {})
            if not isinstance(config, dict) or (value in ("single_call", "first_failure", "backtrace", "handoff_steps") and not config.get("model")):
                raise ValueError("Method options must be an object and single_call requires a local model identifier")
            if "method" in config or "view" in config:
                raise ValueError("Method options cannot override the condition or evidence view")
            options[name] = {"method": value, **config}
    return options


def _load_manifest(path):
    raw = path.read_bytes()
    manifest = json.loads(raw)
    if not isinstance(manifest, dict) or manifest.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Expected evaluation manifest schema_version 1")
    for field in ("experiment_id", "dataset_revision"):
        _required_string(manifest, field)
    for field in ("profiles", "methods", "cases"):
        if not isinstance(manifest.get(field), list) or not manifest[field]:
            raise ValueError(f"Manifest requires a nonempty {field} list")
    profiles = _conditions(manifest, "profiles")
    methods = _conditions(manifest, "methods")
    ids = set()
    for case in manifest["cases"]:
        for field in ("id", "group", "path", "sha256"):
            _required_string(case, field)
        if case["id"] in ids:
            raise ValueError("Duplicate case ID in manifest")
        ids.add(case["id"])
        gold = case.get("gold", {})
        if not isinstance(gold, dict):
            raise ValueError("Expected an evaluator-only gold object for each case")
        if set(gold) == {"agent", "event_id"}:
            _required_string(gold, "agent")
            _required_string(gold, "event_id")
        elif set(gold) != {"expected_status"} or gold["expected_status"] not in (STATUSES - {"operational_failure"}):
            raise ValueError("Cases require exactly one gold origin pair or one expected report status")
    comparisons = manifest.get("comparisons", [])
    if not isinstance(comparisons, list):
        raise ValueError("Manifest comparisons must be a list")
    for cmp in comparisons:
        if not isinstance(cmp, dict):
            raise ValueError("Expected an object for each paired comparison")
        for side in ("left", "right"):
            pair = cmp.get(side)
            if not isinstance(pair, list) or len(pair) != 2 or pair[0] not in profiles or pair[1] not in methods:
                raise ValueError("Each paired contrast needs declared [profile, method] conditions")
    bootstrap = manifest.get("bootstrap", {})
    if not isinstance(bootstrap, dict):
        raise ValueError("Expected a bootstrap configuration object")
    samples, seed = bootstrap.get("samples"), bootstrap.get("seed")
    if type(seed) is not int or type(samples) is not int or not 1 <= samples <= 10000:
        raise ValueError("Set bootstrap.seed and bootstrap.samples (1–10000) to integers")
    return manifest, _digest(raw), profiles, methods


def _score(case, result, row, visible, mapping, original):
    findings = [f for f in result["findings"] if f["role"] == "origin"]
    candidate = findings[0] if findings and result["status"] in ATTRIBUTIONS else None
    # P5 may pseudonymize both the event and actor. Only accept an actor actually
    # attached to the claimed visible event before resolving its trusted mapping.
    predicted = None
    if candidate:
        event = visible.get(candidate["event_id"])
        if event and event["agent"] is not None and candidate["agent"] == event["agent"]:
            predicted = original[mapping[event["id"]]]
    gold = case["gold"]
    row.update({"answered": predicted is not None, "candidate": None, "status": result["status"],
                "usage": result.get("usage", {})})
    if predicted:
        row["candidate"] = {"event_id": predicted["id"], "agent": predicted["agent"]}
    if "event_id" in gold:
        row["origin_visible"] = gold["event_id"] in mapping.values()
        row["agent_match"] = bool(predicted and predicted["agent"] == gold["agent"])
        row["event_match"] = bool(predicted and predicted["id"] == gold["event_id"])
        row["exact_match"] = row["agent_match"] and row["event_match"]
    else:
        row["status_match"] = result["status"] == gold["expected_status"]


def _row(case, profile, method):
    row = {"case": case["id"], "group": case["group"], "profile": profile, "method": method,
           "class": "labelled_origin" if "agent" in case["gold"] else "status_control",
           "status": "operational_failure", "failure_type": None, "profile_eligible": None,
           "view_hash": None, "view_bytes": None, "visible_payload_bytes": None, "visible_events": None,
           "answered": False, "candidate": None, "usage": {}}
    if "agent" in case["gold"]:
        row.update({"origin_visible": None, "agent_match": False, "event_match": False, "exact_match": False})
    else:
        row["status_match"] = False
    return row


def _case_results(case, raw, profiles, methods, record_timing):
    try:
        normalized = evidence.normalize(raw, format=case.get("format", "auto"))
    except (ValueError, UnicodeError) as exc:
        for profile in profiles:
            for method in methods:
                yield {**_row(case, profile, method), "failure_type": f"input_rejection/{type(exc).__name__}"}
        return
    original = {event["id"]: event for event in normalized["events"]}
    gold = case["gold"]
    if "event_id" in gold:
        annotated = original.get(gold["event_id"])
        if not annotated or annotated["agent"] != gold["agent"]:
            raise ValueError(f"Unresolved gold agent and event for case {case['id']}. Check the source-step mapping.")
    for profile, transform in profiles.items():
        service = transform["opaque_service"]
        service_absent = service is not None and not any(e.get("service") == service for e in original.values())
        effective = {**transform, "opaque_service": None} if service_absent else transform
        view = evidence.build_view(normalized, **effective)
        mapping = evidence.source_map(normalized, **effective)
        eligible = not service_absent and evidence.profile_eligibility(normalized, **effective)
        visible = {event["id"]: event for event in view["events"]}
        if set(mapping) != set(visible) or not set(mapping.values()) <= set(original):
            raise ValueError("Evidence adapter returned an inconsistent source mapping")
        view_accounting = {"profile_eligible": eligible, "view_hash": view["view_hash"], "view_bytes": _json_size(view),
                           "visible_payload_bytes": sum(_json_size(e["data"]) for e in visible.values()),
                           "visible_events": len(visible),
                           "mask_effect": "service_absent_no_op" if service_absent else "applied"}
        for method, config in methods.items():
            row = {**_row(case, profile, method), **view_accounting}
            try:
                result = diagnosis.investigate(view, **config)
                if not isinstance(result, dict) or result.get("status") not in STATUSES:
                    raise ValueError("Invalid investigation status")
                diagnosis.validate_findings(view, result)
                _score(case, result, row, visible, mapping, original)
                # Keep locators for an offline audit without redistributing transcript content.
                row["verified_citations"] = [
                    {k: ref[k] for k in ("event_id", "field", "start", "end") if k in ref}
                    for finding in result["findings"] for ref in finding["evidence"]
                ]
                if not record_timing:
                    row["usage"] = {k: v for k, v in row["usage"].items() if k != "elapsed_ms"}
                if result["status"] == "operational_failure":
                    row["failure_type"] = str(result.get("error_type") or "investigator_failure")
            except Exception as exc:
                # An investigator or its adapter can fail independently on one condition.
                row["failure_type"] = f"investigator_exception/{type(exc).__name__}"
            yield row


def _rate(numerator, denominator):
    return numerator / denominator if denominator else None


def _attribution_metrics(rows):
    answered = sum(row["answered"] for row in rows)
    exact = sum(row["exact_match"] for row in rows)
    return {
        "cases": len(rows), "groups": len({r["group"] for r in rows}), "answered": answered, "exact": exact,
        "exact_agent_and_step_all_cases": _rate(exact, len(rows)),
        "agent_accuracy": _rate(sum(r["agent_match"] for r in rows), len(rows)),
        "step_accuracy": _rate(sum(r["event_match"] for r in rows), len(rows)),
        "coverage": _rate(answered, len(rows)), "selective_error": _rate(answered - exact, answered),
    }


def _summary(profile, method, rows):
    labelled = [r for r in rows if r["class"] == "labelled_origin"]
    controls = [r for r in rows if r["class"] == "status_control"]
    usages = [r["usage"] for r in rows]
    usage = {}
    for key in ("model_calls", "input_tokens", "output_tokens"):
        recorded = [u[key] for u in usages if type(u.get(key)) is int and u[key] >= 0]
        usage[key] = {"observed_sum": sum(recorded) if recorded else None, "cases_reporting": len(recorded)}
    return {
        "profile": profile, "method": method, "cases": len(rows), "statuses": dict(Counter(r["status"] for r in rows)),
        "operational_failures": sum(r["failure_type"] is not None for r in rows),
        "failure_types": dict(Counter(r["failure_type"] for r in rows if r["failure_type"])),
        "attribution": _attribution_metrics(labelled),
        "profile_eligible_attribution": _attribution_metrics([r for r in labelled if r["profile_eligible"]]),
        "hidden_origin_attribution": _attribution_metrics([r for r in labelled if r["origin_visible"] is False]),
        "controls": {"cases": len(controls), "status_matches": sum(r["status_match"] for r in controls),
                     "origin_claims": sum(r["answered"] for r in controls)},
        "total_view_bytes": sum(r["view_bytes"] or 0 for r in rows),
        "total_visible_payload_bytes": sum(r["visible_payload_bytes"] or 0 for r in rows),
        "usage": usage,
    }


def _percentile(sorted_samples, fraction):
    position = (len(sorted_samples) - 1) * fraction
    low = math.floor(position)
    high = math.ceil(position)
    return sorted_samples[low] + (sorted_samples[high] - sorted_samples[low]) * (position - low)


def _paired_scores(pairs, bootstrap):
    if not pairs:
        return {"cases": 0, "groups": 0, "delta": None, "cluster_bootstrap_95": None}
    groups = defaultdict(list)
    for left, right in pairs:
        groups[left["group"]].append(int(left["exact_match"]) - int(right["exact_match"]))
    # Resample original tasks, retaining every fault variant in a sampled group.
    clusters = [(sum(values), len(values)) for _, values in sorted(groups.items())]
    difference = sum(d for d, _ in clusters) / len(pairs)
    interval = None
    if len(clusters) >= 2:
        rng = random.Random(bootstrap["seed"])
        estimates = []
        for _ in range(bootstrap["samples"]):
            draw = rng.choices(clusters, k=len(clusters))
            estimates.append(sum(d for d, _ in draw) / sum(size for _, size in draw))
        estimates.sort()
        interval = [_percentile(estimates, 0.025), _percentile(estimates, 0.975)]
    return {"cases": len(pairs), "groups": len(groups), "delta": difference, "cluster_bootstrap_95": interval}


def _compare(spec, conditions, bootstrap):
    left = conditions[tuple(spec["left"])]
    right = {r["case"]: r for r in conditions[tuple(spec["right"])]}
    pairs = [(r, right[r["case"]]) for r in left if r["class"] == "labelled_origin"]
    eligible = [(a, b) for a, b in pairs if a["profile_eligible"] and b["profile_eligible"]]
    return {**spec, "all_cases": _paired_scores(pairs, bootstrap),
            "both_profiles_eligible": _paired_scores(eligible, bootstrap)}


def evaluate(manifest_path):
    """Run a local experiment and return a JSON-compatible report with per-case outcomes."""
    path = Path(manifest_path)
    manifest, digest, profiles, methods = _load_manifest(path)
    record_timing = manifest.get("record_timing", False)
    if type(record_timing) is not bool:
        raise ValueError("record_timing must be true or false")
    rows = []
    for case in manifest["cases"]:
        source = path.parent / case["path"]
        with source.open("rb") as stream:
            raw = stream.read(evidence.MAX_BYTES + 1)
            hasher = hashlib.sha256(raw)
            for chunk in iter(lambda: stream.read(64 * 1024), b""):
                hasher.update(chunk)
        if hasher.hexdigest() != case["sha256"]:
            raise ValueError(f"Source SHA-256 mismatch for case {case['id']}")
        rows.extend(_case_results(case, raw, profiles, methods, record_timing))
    conditions = defaultdict(list)
    for row in rows:
        conditions[row["profile"], row["method"]].append(row)
    versioned_modules = [Path(__file__), Path(evidence.__file__), Path(diagnosis.__file__)]
    model_file = Path(__file__).with_name("model.py")
    if model_file.exists():
        versioned_modules.append(model_file)
    if any(v["method"] in ("first_failure", "backtrace", "handoff_steps") for v in methods.values()):
        versioned_modules.append(Path(__file__).with_name("first_failure.py"))
    if any(v["method"] in ("handoff_steps", "backtrace") for v in methods.values()):
        versioned_modules.append(Path(__file__).with_name("backtrace.py"))
    if any(v["method"] == "handoff_steps" for v in methods.values()):
        versioned_modules.append(Path(__file__).with_name("handoff_steps.py"))
    return {
        "schema_version": SCHEMA_VERSION, "experiment_id": manifest["experiment_id"],
        "dataset_revision": manifest["dataset_revision"], "manifest_sha256": digest,
        "python_version": python_version(),
        "implementation_sha256": {p.name: _digest(p.read_bytes()) for p in versioned_modules},
        "design": {"profiles": profiles, "methods": methods, "bootstrap": manifest["bootstrap"],
                   "record_timing": record_timing},
        "case_count": len(manifest["cases"]), "original_task_groups": len({c["group"] for c in manifest["cases"]}),
        "condition_evaluations": len(rows),
        "conditions": [_summary(p, m, conditions[p, m]) for p in profiles for m in methods],
        "comparisons": [_compare(c, conditions, manifest["bootstrap"]) for c in manifest.get("comparisons", [])],
        "results": rows,
    }

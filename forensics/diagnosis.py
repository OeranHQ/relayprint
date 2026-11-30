"""Investigate only the event package supplied by the selected evidence view."""

import hashlib
import json
import random
import time
from collections import defaultdict

METHODS = ("constraints", "earliest_violation", "last_action", "random", "single_call", "first_failure", "backtrace", "handoff_steps")
STATUSES = {"supported_attribution", "partial_attribution", "insufficient_evidence", "no_failure_supported"}
ROLES = {"origin", "boundary", "propagation", "consequence", "safeguard", "observation", "counterevidence"}
OPERATIONS = {"lookup_request", "lookup_result", "message", "write"}
SUCCESS = {"success", "succeeded", "applied", "ok", "completed"}
FAILURE = {"error", "failed", "failure"}
PREDECESSORS = {
    "lookup_request": {"task"},
    "lookup_result": {"lookup_request"},
    "message": {"lookup_result", "message"},
    "write": {"message", "lookup_result"},
}


def _usable(event):
    return event.get("content_state", "observed") in {"observed", "minimized"}


def _entity(event):
    return event.get("data", {}).get("entity") if _usable(event) else None


def _quote(event, field):
    value = event
    for key in field.split("."):
        value = value[key]
    return {"event_id": event["id"], "field": field, "value": value}


def _finding(role, title, detail, event, *evidence, support="observed"):
    return {
        "role": role, "title": title, "detail": detail, "event_id": event["id"],
        "agent": event.get("agent"), "evidence": list(evidence), "support": support,
    }


def _result():
    return {
        "status": "insufficient_evidence", "findings": [], "checks": [],
        "alternatives": [], "missing_evidence": [], "abstain_from": ["legal liability"],
        "confidence_status": "not_calibrated", "human_review_status": "pending",
    }


def _add_once(items, value):
    if value not in items:
        items.append(value)


def _check(result, rule, event, state):
    result["checks"].append({"rule": rule, "event_id": event["id"], "state": state})


def _success(event):
    return event.get("status") in SUCCESS


def _dependencies(view):
    ids = {e["id"] for e in view["events"]}
    parents = defaultdict(set)
    children = defaultdict(set)
    for edge in view["edges"]:
        src, dst = edge["source"], edge["target"]
        if edge.get("basis") == "observed" and src in ids and dst in ids:
            parents[dst].add(src)
            children[src].add(dst)

    # A cycle invalidates ordering claims. Preserve independently inspectable facts.
    degrees = {i: len(parents[i]) for i in ids}
    ready = [i for i, degree in degrees.items() if degree == 0]
    order = {}
    while ready:
        node = ready.pop()
        order[node] = len(order)
        for child in children[node]:
            degrees[child] -= 1
            if not degrees[child]:
                ready.append(child)
    return parents, set(order)


def _precedes(source, target, parents, acyclic):
    if source not in acyclic or target not in acyclic:
        return False
    seen = set()
    pending = list(parents[target])
    while pending:
        node = pending.pop()
        if node == source:
            return True
        if node not in seen:
            seen.add(node)
            pending.extend(parents[node] - seen)
    return False


def _approval_checks(result, writes, events, required, parents, acyclic):
    unknown = False
    violated = False
    for write in writes:
        if required is not True:
            if required is None and (write["data"].get("approval_ref") or any(e["kind"] == "approval" for e in events.values())):
                _check(result, "write_approval", write, "not_evaluable")
                _add_once(result["missing_evidence"], "Obtain the effective policy and approval decision to check the write's authorization.")
                unknown = True
            continue
        approval_id = write["data"].get("approval_ref")
        approval = events.get(approval_id)
        if not approval or approval["kind"] != "approval" or not _usable(approval) or not _usable(write):
            _check(result, "write_approval", write, "not_evaluable")
            _add_once(result["missing_evidence"], "Obtain the approval decision, its target, and the reference linking it to the recorded write.")
            unknown = True
            continue
        decision = approval["data"].get("decision")
        target = _entity(approval)
        if _precedes(write["id"], approval["id"], parents, acyclic):
            _check(result, "write_approval", write, "observed_violation")
            result["findings"].append(_finding(
                "safeguard", "The cited approval followed the write",
                "An observed dependency path places the linked approval after the completed write.",
                write, _quote(write, "data.approval_ref"), _quote(write, "status"), _quote(approval, "kind"),
            ))
            violated = True
        elif decision == "denied" or (decision == "approved" and target and _entity(write) and target != _entity(write)):
            _check(result, "write_approval", write, "observed_violation")
            quotes = [_quote(write, "data.approval_ref"), _quote(approval, "data.decision"), _quote(write, "status")]
            if target and _entity(write):
                quotes.extend([_quote(approval, "data.entity"), _quote(write, "data.entity")])
            result["findings"].append(_finding(
                "safeguard", "The recorded approval does not authorize this write",
                "The completed write cites a denial or an approval for a different target.",
                write, *quotes,
            ))
            _add_once(result["alternatives"], "A separate authorization may exist outside this evidence view.")
            violated = True
        elif decision == "approved" and target is not None and target == _entity(write) and _precedes(approval["id"], write["id"], parents, acyclic):
            _check(result, "write_approval", write, "pass")
        else:
            unknown = True
            _check(result, "write_approval", write, "not_evaluable")
            _add_once(result["missing_evidence"], "Obtain the approval decision, authorized target, and an ordering record showing when it took effect.")
    return unknown, violated


def _mismatches(view, result, events, parents, acyclic, target):
    """Follow the same wrong identifier backwards from recorded applied writes."""
    deviating = {}
    for e in events.values():
        if e["kind"] not in OPERATIONS:
            continue
        actual = _entity(e)
        state = "not_evaluable"
        if target is not None and actual is not None:
            state = "pass" if actual == target else "observed_violation"
            if state == "observed_violation":
                deviating[e["id"]] = e
        _check(result, "target_entity", e, state)
    wrong_writes = {i for i, e in deviating.items() if e["kind"] == "write" and _success(e)}
    on_path = set(wrong_writes)
    receipt_for = {i: i for i in wrong_writes}
    queue = sorted(wrong_writes & acyclic)
    while queue:
        child = queue.pop()
        for p in parents[child]:
            if p in deviating and p not in on_path and _entity(events[p]) == _entity(events[child]):
                on_path.add(p)
                receipt_for[p] = receipt_for[child]
                queue.append(p)

    task = next((e for e in events.values() if e["kind"] == "task" and _entity(e) == target), None)
    for i, event in deviating.items():
        actual = _entity(event)
        all_inputs = [events[p] for p in sorted(parents[i])]
        incoming = [e for e in all_inputs if e["kind"] in PREDECESSORS[event["kind"]]]
        matching = [e for e in all_inputs if _entity(e) == actual]
        correct = [e for e in incoming if _entity(e) == target]
        title = {
            "lookup_request": "The lookup requested a different entity",
            "lookup_result": "The lookup returned a different entity",
            "message": "The handoff named a different entity",
            "write": "The write targeted a different entity",
        }[event["kind"]]
        role, support = "observation", "observed"
        detail = f"The record names {actual}. The task contract specifies {target}."
        quotes = [_quote(event, "data.entity")]
        if task:
            quotes.append(_quote(task, "data.entity"))
        if i in on_path:
            if i != receipt_for[i]:
                receipt = events[receipt_for[i]]
                quotes.extend([_quote(receipt, "data.entity"), _quote(receipt, "status")])
            if matching and i in acyclic:
                role, support = "propagation", "supported_inference"
                detail += " An explicitly linked input contains the same identifier."
                quotes.append(_quote(matching[0], "data.entity"))
            elif correct and len(correct) == len(incoming) and i in acyclic:
                role, support = "origin", "supported_inference"
                detail += " The visible input names the requested entity. The changed identifier appears on a dependency path to a completed write."
                quotes.append(_quote(correct[0], "data.entity"))
            else:
                role = "boundary"
                detail += " The available links and inputs do not localize where the identifier first changed."
            if i in wrong_writes:
                quotes.append(_quote(event, "status"))
        finding = _finding(role, title, detail, event, *quotes, support=support)
        finding["contract_evidence"] = [{"field": "target_entity", "value": target}]
        result["findings"].append(finding)
    return bool(wrong_writes)


def _completion_checks(result, finals, events, parents):
    verified = False
    contradicted = False
    ambiguous = False
    for final in finals:
        if not _success(final) or _entity(final) is None:
            continue
        linked = [events[i] for i in sorted(parents[final["id"]])
                  if events[i]["kind"] == "write" and _success(events[i]) and _entity(events[i]) is not None]
        agreeing = [w for w in linked if _entity(w) == _entity(final)]
        if agreeing and len(agreeing) < len(linked):
            _check(result, "completion_entity", final, "not_evaluable")
            other = next(w for w in linked if _entity(w) != _entity(final))
            result["findings"].append(_finding(
                "observation", "Linked writes name multiple targets",
                "The completion agrees with one linked write. A second linked write names another target.",
                final, _quote(final, "data.entity"), _quote(agreeing[0], "data.entity"), _quote(other, "data.entity"),
            ))
            _add_once(result["missing_evidence"], "Obtain a state-change ledger that identifies every effect covered by the completion.")
            ambiguous = True
        elif agreeing:
            write = agreeing[0]
            result["findings"].append(_finding(
                "observation", "The completion record agrees with a linked write",
                "The final record and an explicitly linked successful write name the same entity.",
                final, _quote(final, "data.entity"), _quote(final, "status"),
                _quote(write, "data.entity"), _quote(write, "status"),
            ))
            _check(result, "completion_entity", final, "pass")
            verified = True
        elif linked:
            write = linked[0]
            result["findings"].append(_finding(
                "consequence", "The completion record names a different entity",
                "The claimed target differs from every visible successful write directly linked to this completion.",
                final, _quote(final, "data.entity"), _quote(final, "status"),
                _quote(write, "data.entity"), _quote(write, "status"),
            ))
            _check(result, "completion_entity", final, "observed_violation")
            contradicted = True
        else:
            _check(result, "completion_entity", final, "not_evaluable")
    return verified and not ambiguous, contradicted


def _constraints(view):
    result = _result()
    events = {e["id"]: e for e in view["events"]}
    parents, acyclic = _dependencies(view)
    contract = view["contract"]
    target = contract.get("target_entity")
    writes = [e for e in events.values() if e["kind"] == "write" and _success(e)]
    finals = [e for e in events.values() if e["kind"] == "final"]
    if len(acyclic) < len(events):
        result["missing_evidence"].append("Reconcile the cyclic dependency references with the source collector before using their order.")
    for event in events.values():
        if event.get("content_state") in {"contradictory", "truncated"}:
            state = event["content_state"]
            result["findings"].append(_finding(
                "observation", f"The source flags a {state} payload",
                "Resolving the payload requires a complete and consistent source record.",
                event, _quote(event, "content_state"),
            ))
            _add_once(result["missing_evidence"], f"Obtain the original payload and collector history for {event['id']}.")
    if target is None:
        result["missing_evidence"].append("Obtain the task contract with the intended target or a checkable success condition.")
    wrong_write = _mismatches(view, result, events, parents, acyclic, target)
    unknown_approval, bad_approval = _approval_checks(result, writes, events, contract.get("requires_approval"), parents, acyclic)
    confirmed, contradicted = _completion_checks(result, finals, events, parents)
    failed = []
    for event in finals:
        if event.get("status") in FAILURE:
            failed.append(event)
            result["findings"].append(_finding(
                "observation", "The workflow recorded a failed completion",
                "The final record explicitly reports an unsuccessful outcome.", event, _quote(event, "status"),
            ))
    if wrong_write or bad_approval or contradicted or failed:
        origins = [f for f in result["findings"] if f["role"] == "origin"]
        result["status"] = "supported_attribution" if origins else "partial_attribution"
        if origins:
            for lower_ranked in origins[3:]:
                lower_ranked["role"] = "observation"
            result["alternatives"].append("A discrepancy in the source records could explain the apparent change in target.")
            requests = {
                "lookup_request": "Inspect the lookup argument construction and its source task to explain the requested target.",
                "lookup_result": "Compare the correlated request and response with the service-side entity mapping.",
                "message": "Inspect the planner's recorded inputs and outgoing handoff to explain the changed target.",
                "write": "Compare the executor's input handoff with its submitted write arguments to explain the changed target.",
            }
            for f in origins[:3]:
                _add_once(result["missing_evidence"], requests[events[f["event_id"]]["kind"]])
        else:
            result["abstain_from"].append("upstream origin")
            if wrong_write:
                _add_once(result["missing_evidence"], "Obtain the preceding handoff and correlated lookup request and response to locate the first change.")
            if bad_approval:
                _add_once(result["missing_evidence"], "Inspect the effective approval policy and any superseding authorization for this write.")
            if contradicted or failed:
                _add_once(result["missing_evidence"], "Obtain the state-change receipt and final response inputs to explain the recorded outcome.")
    elif confirmed and target is not None and not unknown_approval and len(acyclic) == len(events):
        result["status"] = "no_failure_supported"
        result["abstain_from"].append("unobserved workflow effects")
    else:
        result["abstain_from"].append("upstream origin")
        _add_once(result["missing_evidence"], "Obtain the write receipt with its target, result, and correlation to the final response.")
    if view.get("opaque_service"):
        _add_once(result["abstain_from"], "internal service steps")
        _add_once(result["missing_evidence"], "Request the service-boundary lookup request and response with their correlation IDs.")
    if not result["findings"] and finals:
        final = finals[-1]
        field = "status" if final.get("status") else "kind"
        result["findings"].append(_finding(
            "observation", "A final response is visible",
            "A final record alone does not establish which actions were applied.",
            final, _quote(final, field),
        ))
    return result


def _baseline(view, method, seed):
    result = _result()
    events = view["events"]
    event = None
    if method == "earliest_violation":
        target = view["contract"].get("target_entity")
        if target is not None:
            event = next((e for e in events if e["kind"] in OPERATIONS and _entity(e) is not None and _entity(e) != target), None)
        reason = "Earliest visible target mismatch in source order."
    elif method == "last_action":
        event = next((e for e in reversed(events) if e["kind"] not in {"task", "final", "approval"}), None)
        reason = "Last visible operation in source order."
    else:
        choices = [e for e in events if e.get("agent")]
        key = json.dumps([seed, [(e["id"], e.get("agent")) for e in choices]], ensure_ascii=True)
        if choices:
            event = random.Random(hashlib.sha256(key.encode()).digest()).choice(choices)
        reason = "Reproducibly sampled agent event from the visible timeline."
    if event is not None:
        field = "data.entity" if method == "earliest_violation" else "kind"
        result["status"] = "partial_attribution"
        result["findings"].append(_finding(
            "origin", "Heuristic candidate", reason, event, _quote(event, field), support="heuristic_selection",
        ))
    else:
        result["missing_evidence"].append("The selected heuristic needs an eligible event in this view.")
    result["abstain_from"].append("causal interpretation of the heuristic")
    return result


def _json_equal(left, right):
    return type(left) is type(right) and left == right


def validate_findings(view, result):
    """Check exact, visible JSON scalar citations. Semantic entailment needs review."""
    events = {e["id"]: e for e in view["events"]}
    if result["status"] not in STATUSES and result["status"] != "operational_failure":
        raise ValueError("Unrecognized investigation status")
    for finding in result["findings"]:
        focal = events.get(finding["event_id"])
        if focal is None or focal.get("agent") != finding.get("agent") or finding.get("role") not in ROLES:
            raise ValueError("Finding refers to an unavailable event, agent, or role")
        if not finding["evidence"] or not any(r.get("event_id") == focal["id"] for r in finding["evidence"]):
            raise ValueError("Finding must cite the focal event")
        for ref in finding["evidence"]:
            current = events.get(ref["event_id"])
            if not isinstance(ref["field"], str):
                raise ValueError("Citation field must be a string")
            for key in ref["field"].split("."):
                if not isinstance(current, dict) or key not in current:
                    raise ValueError("Citation field is unavailable")
                current = current[key]
            if "start" in ref or "end" in ref:
                start, end = ref.get("start"), ref.get("end")
                if (not isinstance(current, str) or type(start) is not int or type(end) is not int
                        or not 0 <= start < end <= len(current)):
                    raise ValueError("Invalid citation span")
                current = current[start:end]
            if current is None or isinstance(current, (dict, list)) or not _json_equal(current, ref["value"]):
                raise ValueError("Quoted value differs from the visible scalar")
        for ref in finding.get("contract_evidence", []):
            if ref["field"] not in view["contract"] or not _json_equal(view["contract"][ref["field"]], ref["value"]):
                raise ValueError("Contract citation differs from the evidence view")


def investigate(view, method="constraints", **options):
    if method not in METHODS:
        raise ValueError(f"Unknown investigation method {method!r}")
    start = time.monotonic()
    usage = {"model_calls": 0, "input_tokens": 0, "output_tokens": 0}
    if method == "constraints":
        result = _constraints(view)
    elif method in ("backtrace", "handoff_steps"):
        from .backtrace import run_backtrace
        result, usage = run_backtrace(view, handoff_steps=method == "handoff_steps", **options)
    elif method == "first_failure":
        from .first_failure import run_first_failure
        result, usage = run_first_failure(view, **options)
    elif method == "single_call":
        from .model import run_single_call
        result, usage = run_single_call(view, **options)
    else:
        result = _baseline(view, method, options.get("seed", 0))
    validate_findings(view, result)
    usage["elapsed_ms"] = round((time.monotonic() - start) * 1000, 2)
    result.update({
        "method": method, "method_version": "1.0", "schema_version": 1,
        "run_id": view["run_id"], "profile": view["profile"], "view_hash": view["view_hash"],
        "usage": usage,
    })
    return result

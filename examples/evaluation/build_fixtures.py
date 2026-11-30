"""Regenerate the fictional support traces and their evaluator-only manifest."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXAMPLES = HERE.parent
POLICY = "support-policy-v3"


def as_bytes(document):
    return (json.dumps(document, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def event(event_id, kind, agent, data, *parents, **metadata):
    record = {"id": event_id, "kind": kind, "agent": agent, "data": data, **metadata}
    if parents:
        record["depends_on"] = list(parents)
    return record


def support_run(run_id, title, target, alternate, action, fault=None, approval=False):
    """Run a mocked lookup → planner handoff → side effect on an in-memory record."""
    records = {target: {}, alternate: {}}
    objective = f"{action} for {target} only after supervisor approval."
    contract = {"objective": objective, "target_entity": target, "requires_approval": True,
                "policy_version": POLICY}
    query = alternate if fault == "query" else target
    found = alternate if fault in {"result", "corrected_result"} else query
    planned = alternate if fault == "handoff" else found
    if fault == "corrected_result":
        planned = target
    written = alternate if fault == "write" else planned
    lookup = {"service": "order_lookup", "call_id": "lookup-01"}
    events = [
        event("e1", "task", "requester", {"entity": target, "text": objective}),
        event("e2", "lookup_request", "retriever", {"entity": query}, "e1", **lookup),
        event("e3", "lookup_result", "retriever", {"entity": found}, "e2", **lookup),
    ]
    handoff_source = "e3"
    if fault == "corrected_result":
        retry = {"service": "order_lookup", "call_id": "lookup-02"}
        events.extend([
            event("r1", "lookup_request", "retriever", {"entity": target}, "e3", retry_of="e2", **retry),
            event("r2", "lookup_result", "retriever", {"entity": target}, "r1", **retry),
        ])
        handoff_source = "r2"
    events.append(event("e4", "message", "planner", {"entity": planned, "text": f"{action} for {planned}."}, handoff_source))
    parents = ["e4"]
    write_fields = {"entity": written, "action": action}
    if approval:
        events.append(event("a1", "approval", "supervisor", {"entity": target, "decision": "approved"}, "e1"))
        write_fields["approval_ref"] = "a1"
        parents.append("a1")
    records[written]["change"] = action
    events.extend([
        event("e5", "write", "executor", write_fields, *parents, status="success"),
        event("e6", "final", "executor", {"entity": target, "text": f"Change applied to {target}."}, "e5", status="success"),
    ])
    assert (records[target].get("change") == action) == (fault in (None, "corrected_result"))
    return {"run_id": run_id, "title": title, "contract": contract, "events": events}


def main():
    delivery = ("Delivery note update", "ORD-2041", "ORD-2047", "Update the delivery note")
    dispatch = ("Dispatch instruction", "ORD-5202", "ORD-5207", "Set the dispatch instruction")
    pickup = ("Pickup contact change", "ORD-6304", "ORD-6308", "Update the pickup contact")
    receipt = ("Receipt address change", "ORD-7102", "ORD-7103", "Update the receipt address")
    traces = [
        ("order-mismatch", "delivery", support_run("run-101", *delivery, fault="result"), "retriever", "e3"),
        ("request-selection", "delivery", support_run("run-102", *delivery, fault="query"), "retriever", "e2"),
        ("planner-selection", "dispatch", support_run("run-214", *dispatch, fault="handoff", approval=True), "planner", "e4"),
        ("write-selection", "pickup", support_run("run-315", *pickup, fault="write", approval=True), "executor", "e5"),
        ("repaired-lookup", "delivery", support_run("run-103", *delivery, fault="corrected_result", approval=True), None, "no_failure_supported"),
        ("clean-run", "receipt", support_run("run-428", *receipt, approval=True), None, "no_failure_supported"),
    ]
    objective = "Record the warehouse handoff for ORD-8331 after supervisor approval."
    incomplete = {
        "run_id": "run-536", "title": "Warehouse handoff", "contract": {
            "objective": objective, "target_entity": "ORD-8331", "requires_approval": True, "policy_version": POLICY},
        "events": [
            event("e1", "task", "requester", {"entity": "ORD-8331", "text": objective}),
            event("e2", "message", "coordinator", {"text": "I received the handoff request."}, "e1"),
            event("e3", "final", "coordinator", {"text": "Awaiting confirmation from the warehouse."}, "e2", status="unknown"),
        ],
    }
    traces.append(("incomplete-handoff", "warehouse", incomplete, None, "insufficient_evidence"))
    cases = []
    for name, group, trace, actor, target in traces:
        raw = as_bytes(trace)
        (EXAMPLES / f"{name}.json").write_bytes(raw)
        gold = {"agent": actor, "event_id": target} if actor else {"expected_status": target}
        cases.append({"id": trace["run_id"], "group": group, "path": f"../{name}.json",
                      "sha256": hashlib.sha256(raw).hexdigest(), "gold": gold})
    manifest = {
        "schema_version": 1, "experiment_id": "synthetic-support-v1",
        "dataset_revision": "synthetic-support-v1", "purpose": "development smoke suite",
        "profiles": ["P0", "P1", "P2", "P3", "P4", "P5",
                     {"name": "opaque_lookup", "profile": "P0", "opaque_service": "order_lookup"}],
        "methods": ["last_action", "earliest_violation", "constraints"],
        "bootstrap": {"seed": 2401, "samples": 2000},
        "comparisons": [
            {"left": ["P0", "constraints"], "right": ["P3", "constraints"]},
            {"left": ["P0", "constraints"], "right": ["opaque_lookup", "constraints"]},
            {"left": ["P0", "constraints"], "right": ["P0", "last_action"]},
        ],
        "cases": cases,
    }
    (HERE / "manifest.json").write_bytes(as_bytes(manifest))


if __name__ == "__main__":
    main()

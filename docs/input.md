# Evidence files and logging profiles

The importer accepts one local case per file. Native JSON and JSONL use the same event schema. A separate adapter reads the original Who & When per-trace JSON files. Import preserves the exact file for provenance and projects supported fields into a normalized record.

## Native JSON

```json
{
  "run_id": "support-17",
  "title": "Delivery note update",
  "contract": {
    "objective": "Update the delivery note for A.",
    "target_entity": "A",
    "requires_approval": true,
    "policy_version": "v3"
  },
  "events": [
    {"id": "t", "kind": "task", "agent": "requester", "data": {"entity": "A", "text": "Update the delivery note for A."}},
    {"id": "q", "kind": "lookup_request", "agent": "retriever", "service": "orders", "call_id": "c1", "data": {"entity": "A"}},
    {"id": "r", "kind": "lookup_result", "agent": "retriever", "service": "orders", "call_id": "c1", "data": {"entity": "B"}},
    {"id": "w", "kind": "write", "agent": "executor", "status": "success", "depends_on": ["r"], "data": {"entity": "B"}},
    {"id": "f", "kind": "final", "agent": "executor", "depends_on": ["w"], "data": {"text": "Update complete."}}
  ]
}
```

| Field | Meaning |
| --- | --- |
| `run_id`, `title` | Optional case identity and display name. An absent ID derives from the source checksum. Supply a neutral title when using labeled research data. |
| `contract` | Optional task context with the four fields shown above. Missing fields remain unknown. Put an approval decision in its own event. |
| `events` | Required, nonempty array in recorded source order. Every event requires a unique string `id` and a supported `kind`. |
| `agent`, `service` | Optional actor and emitting service identifiers. Attach the service to the records it produced. For opaque-service studies, record independent caller-side observations with the caller's own service identifier. |
| `status`, `timestamp` | Optional source status and timestamp strings. Event order follows file order. Timestamp strings remain literal. |
| `depends_on`, `retry_of` | Optional array of prerequisite event IDs and optional original event ID for a retry. |
| `call_id` | Optional run-wide correlation ID. One unique request and one unique result with that ID produce a `call_result` edge. |
| `data` | Optional object of scalar fields. Supported keys are `entity`, `text`, `role`, `action`, `approval_ref`, `decision`, `artifact_ref`, `version`, `required_version`, `policy_version` and `requires_approval`. A write's `approval_ref` points to an approval event ID. |
| `content_state` | Optional source-level statement about the entire event payload. Accepted states are `observed`, `unknown`, `redacted`, `inaccessible`, `truncated`, `not_collected` and `contradictory`. When omitted, recognized payload fields imply `observed`. Empty payloads default to `unknown`. |

Supported event kinds are `task`, `lookup_request`, `lookup_result`, `message`, `approval`, `write`, `final`, `context`, `tool_call`, `tool_result`, `error` and `event`. Use the generic `event` kind for a source record that has no closer equivalent. The presence of a write record alone does not establish successful completion. Record an observed result in `status`. The domain rules use scalar entity IDs and approval decisions. Nested arbitrary tool arguments require a source-specific adapter.

Scalar data and contract fields take strings. Version fields also accept integers. `requires_approval` takes a JSON boolean. Null fields represent unknown values. Unrecognized keys are excluded at every supported object level. Malformed recognized fields, duplicate JSON keys, duplicate event IDs, unsupported kinds and incompatible content-state declarations fail the import. Use UTF-8 input up to 4 MiB with at most 2,000 events and 32 explicit prerequisites per event.

## Native JSONL

Supply one event object per line. An optional first metadata line carries `run_id`, `title` and `contract`. Empty lines are allowed. This example has two events at source lines 2 and 3.

```jsonl
{"run_id":"check-19","contract":{"objective":"Record the decision."}}
{"id":"req","kind":"task","data":{"text":"Record the decision."}}
{"id":"out","kind":"final","depends_on":["req"],"data":{"text":"Decision recorded."}}
```

## Who & When

Use a single JSON object from the authors' Hand-Crafted or Algorithm-Generated directory. The adapter accepts a `history` array. A turn's `name` identifies the actor when present. Otherwise its `role` identifies the speaker. The hand-crafted format's thought, termination-condition and directed-message suffixes are preserved verbatim in `data.role`, with the actor stored separately. `question` becomes the observed objective and `question_ID` supplies the case identifier when present.

`turn-0` maps to `#/history/0`, `turn-1` to `#/history/1`, and so on. The original array index is zero-based. History adjacency supplies source order only. A first human/user turn is a task record. Explicit thought and termination-condition roles become context. Remaining turns are messages. A file that ends on an internal agent message can have no observed final boundary event.

The importer reads only the fields above. Benchmark blame labels, correction flags, private annotation text, reference answers and top-level system prompts stay out of the normalized data. The adapter does retain text already present in the observed transcript, including commentary by agents. Each separately acquired artifact needs its own revision and checksum when constructing a research corpus. The repository includes original synthetic examples. Third-party traces are obtained separately by their users under the source's terms. [Who & When dataset card](https://huggingface.co/datasets/Kevin355/Who_and_When) · [Hand-crafted source format](https://huggingface.co/datasets/Kevin355/Who_and_When/blob/59b9fcba1aaed7bbf206b5f4d3c68b8face2f49c/Who%26When/Hand-Crafted/54.json) · [Generated source format](https://huggingface.co/datasets/Kevin355/Who_and_When/blob/a780398fbdcf9a8b6701e73ed2d1737ede99e4de/Who%26When/Algorithm-Generated/28.json)

## Evidence profiles

| Profile | Retained evidence |
| --- | --- |
| P0 · Maximum available | All fields supported by the adapter and present in the case. |
| P1 · Boundary only | Task and final records, their observed status, public payload, actor, task objective and target. Compact view-relative references protect original event positions. |
| P2 · Operational metadata | P1 plus other event identities, kinds, actors, services, statuses, timestamps, correlation IDs and explicit relationships. |
| P3 · Messages | P2 plus observed message payloads. |
| P4 · Messages and tools | P3 plus observed lookup, write and generic tool payloads. Approval reference IDs on visible writes may appear. |
| P5 · Minimized content | Full event structure with case-local typed aliases for actor, service, event, entity, artifact, version, policy and call identifiers. Retains structured approval requirements and recognized decisions, recognized operation statuses and entity equality. Removes prose, original titles, timestamps and literal identifiers. |

P1 through P4 omit structured policy requirements, policy versions and approval decisions. An original boundary message can itself mention an approval requirement. These profiles model record and field access. A fact repeated in a retained message can therefore survive. `withheld_by_profile` means the profile denies a payload family. It makes no claim about what was originally collected. P5 uses `minimized` when content has been removed. Its aliases are deterministic in a given view. The same alias in another case has no identity relationship.

Opaque-service selection removes all records from one exactly named emitting service, before any visible graph or diagnostics are built. Independent caller-side records survive this operation. All surviving events receive compact view-relative identities, source indexes and pointers. The case descriptor becomes generic. Explicit references to removed records disappear. No hidden links are inferred across that gap. Visible prose may describe a service response. The modeled condition assumes the service's identity is known. P5 replaces its display name with a generic label.

Normalization and view generation have separate versioned hashes. `source_hash` is SHA-256 of the exact supplied file bytes. `normalized_hash` and `view_hash` use deterministic sorted-key JSON. The raw checksum is retained as a reviewer provenance handle even in minimized views, so exports of one artifact are linkable. These transforms are local research controls. Hashes establish identity relative to the captured bytes. A normalized `source_ref` identifies a raw JSON pointer or a physical JSONL line. In a reindexed view, `view#/events/n` identifies the nth visible record. The trusted-side `source_map()` relates that ID back to its source record for evaluation or authorized review. The mapping and raw import diagnostics are never included by `build_view()`.

Dependencies come from declared prerequisites, explicitly identified retries and unambiguous request/result identifiers. All edges identify both visible endpoints. Cycles remain in the graph and generate an ordering diagnostic. Unresolved or ambiguous relationships generate a diagnostic wherever the visible record supports one. File order and graph links carry different meanings. Neither establishes that an earlier event caused a later outcome.

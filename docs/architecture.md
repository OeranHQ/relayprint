# Architecture

The workbench uses Python's standard library, SQLite, and a browser frontend written in HTML, CSS, and JavaScript. The browser uses the deterministic investigator. The CLI and evaluation harness can also call an installed local Ollama model over loopback.

```mermaid
flowchart LR
    Source[Trace file] --> Normalize[Normalize and retain source pointers]
    Normalize --> View[Build the selected evidence view]
    View --> Diagnose[Investigate and verify citations]
    Diagnose --> Report[Review or export]
    Source --> Store[Preserve original file by SHA-256]
    Store --> Normalize
```

## Code map

| Responsibility | Entry point |
| --- | --- |
| CLI commands and exit codes | [`forensics/__main__.py`](../forensics/__main__.py) |
| Input adapters, logging profiles, masks, and visible graph edges | [`evidence.normalize` and `evidence.build_view`](../forensics/evidence.py) |
| Deterministic rules, investigator dispatch, and validation of visible citations | [`diagnosis.investigate` and `diagnosis.validate_findings`](../forensics/diagnosis.py) |
| Browser routes and loopback server | [`forensics/server.py`](../forensics/server.py) · [Browser assets](../forensics/static) |
| Case storage, shared report assembly, and review identity | [`store.CaseStore` and `store.investigation`](../forensics/store.py) |
| Local model transport and experimental methods | [`model.py`](../forensics/model.py) · [`first_failure.py`](../forensics/first_failure.py) · [`backtrace.py`](../forensics/backtrace.py) · [`handoff_steps.py`](../forensics/handoff_steps.py) |
| Paired experiment execution and scoring | [`forensics/evaluation.py`](../forensics/evaluation.py) · [Manifests and scripts](../examples/evaluation) |

## Evidence and reviews

- **Acquisition.** Browser and CLI imports retain the original bytes at `<data-dir>/raw/<sha256>`. The store checks the digest when reopening a case. It keeps the case catalog and append-only reviews in SQLite. Back up the entire data directory with the server stopped.
- **Visibility.** Normalization records source positions and maps supported fields. A profile and optional service mask determine which records and fields remain visible. Graph reconstruction uses that view. Some profiles also replace event identifiers, so use `locate` with the same profile and mask when mapping a visible event back to the original source. [Input contract](input.md)
- **Findings.** Citations point to visible fields or exact excerpts. Validation checks the event, speaker, and quoted value. Whether the quote supports the explanation still requires judgment. Keep benchmark annotations, hidden fields, and reviewer notes outside the investigator input.
- **Review identity.** A review belongs to a case and the specific analysis ID. A review saved against one evidence view does not carry over to a different diagnosis. The report endpoint exports the selected view and its associated reviews. The source file stays in the case library.

## Scope

The workbench is a single-machine analyst tool. Structured diagnosis covers a limited set of task contracts. Free-form transcripts can be inspected in the timeline, and automatic attribution on longer conversations remains experimental. Local file adapters, rules, and evidence display have separate test coverage. [Contributor checks](../CONTRIBUTING.md#run-the-relevant-checks) · [Research results](research.md)

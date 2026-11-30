# Paired evaluation

From the project directory, run the frozen development experiment locally.

```sh
python3 -m forensics evaluate examples/evaluation/manifest.json -o /tmp/forensics-results.json
python3 -m unittest -v tests.test_evaluation
```

The default configuration uses Python alone. It runs the same seven traces under six logging profiles and one opaque-service view with three deterministic methods. The 147 condition evaluations represent five original user tasks. Two alternative injected faults and one repaired variant share the delivery-note task.

## Measured development results

Four traces contain a known first divergent event that changes the final record. The other three cover a clean approved write, a corrected lookup followed by an approved write, and a handoff with an unresolved outcome.

| Evidence and method | Exact origins / 4 faults | Answered origins / 4 faults | Origin claims on 3 controls |
| --- | ---: | ---: | ---: |
| Maximum available, constraints | 4 / 4 | 4 / 4 | 0 |
| Maximum available, first visible mismatch | 4 / 4 | 4 / 4 | 1 |
| Maximum available, last action | 1 / 4 | 4 / 4 | 3 |
| Boundary only, constraints | 0 / 4 | 0 / 4 | 0 |
| Messages, constraints | 0 / 4 | 0 / 4 | 0 |
| Messages and tools, constraints | 4 / 4 | 4 / 4 | 0 |
| Minimized, constraints | 4 / 4 | 4 / 4 | 0 |
| Lookup service hidden, constraints | 1 / 4 | 1 / 4 | 0 |

The first-mismatch method names the first incorrect lookup response as an origin even in the repaired control. The dependency method follows the corrected lookup to the eventual write and reports that the available records support no task failure. With lookup internals removed, the dependency method still localizes a wrong write downstream of a correct handoff. It identifies neither hidden lookup origin. All 147 evaluations completed with zero model calls.

These hand-authored scenarios exercise code paths. Four injected faults from three user tasks provide little information about accuracy on production traffic or third-party benchmarks. The cluster bootstrap uses those three labelled groups. For the full versus opaque lookup comparison, the observed difference was 0.75 and its resampled 95% interval spanned 0.00 to 1.00.

## Reading the JSON report

- Each condition reports exact agent and event matches over **all cases with a labelled origin**. A first-ranked origin counts only when both its event and its actor match the trusted source record. The evaluator verifies the visible actor before translating any pseudonymous IDs. A boundary finding, missing origin, invalid output, timeout or abstention earns zero exact matches.
- Coverage measures how often the investigator names an origin on labelled cases. Selective error counts incorrect named origins among all named origins. A JSON null means the denominator was zero.
- Controls have separate counts for matching the expected report status and for naming an origin. The status label describes the supplied source case. A sparse view may warrant abstention even when the full source supports a stronger conclusion. Inspect the status histogram when comparing sparse-view control scores.
- The all-cases table includes sources without the field family a profile normally reveals. The profile-eligible table restricts the denominator to cases with a qualifying source family. The hidden-origin table counts cases whose labelled event was removed. If the selected service is absent in a source, the evaluator uses the base profile and marks the mask as a no-op. Those cases stay out of the eligible subset for that mask.
- Retained view bytes count the UTF-8 bytes of compact, sorted JSON including envelope metadata. Visible payload bytes sum the same serialization of the retained event data objects. Byte counts measure the size of a recorded representation. Identifying or sensitive content still requires a separate audit.
- Every row records the selected view hash, case, group, candidate, status, failure category and actual model usage where available. Unknown token counts remain null. Set the manifest field `record_timing` to true to include measured elapsed milliseconds per row. The frozen offline configuration omits wall-clock timings so repeat runs with the same source code and Python version produce identical JSON.
- Every planned contrast reports the first condition minus the second on exact origin agreement. Uncertainty uses a seeded percentile bootstrap of original task groups and keeps every member of a sampled group. One-group comparisons have a null interval.

## Trace provenance

All shipped traces are fictional. The generator runs a mocked lookup, planner, and executor against an in-memory record set and emits the captured request, response, handoff and write. For the incomplete case it emits the three observable records directly. No customer data, external corpus, model responses or network services are required.

The evaluator-only manifest identifies the cases, source SHA-256 hashes, groups, annotations, transformations, methods and bootstrap seed. Investigation inputs contain the resulting evidence view. Only the scorer reads the manifest's gold agent, decisive event and control status. The result also contains the Python version and SHA-256 digests of the implementation modules. Preserve the manifest, source files, code and result JSON together to reproduce a particular run.

The generator deliberately overwrites the packaged synthetic traces and manifest when run. Execute it only when changing the synthetic specification.

```sh
python3 examples/evaluation/build_fixtures.py
```

## Running a different experiment

Copy the manifest and point each case's `path` to its local source, resolved relative to the manifest's directory. Give it a new experiment ID and a dataset revision. Fill in the exact SHA-256 of the file bytes, the independent original task group and a manually verified label. A digest mismatch or unresolved gold mapping aborts the experiment. A hash-matching file with invalid trace syntax appears as input rejection on every scheduled condition.

For a local Who&When source, set the case's `format` to `who_when`. The normalized ID `turn-4` refers to the fifth history entry, with source pointer `#/history/4`. Verify the dataset's native step convention and speaker name against the source before constructing `gold`. Keep all variants and repeated trials of a task in the same original task group. Domain-specific entity checks may abstain on free-form conversations.

To compare an installed local Ollama model, add a method entry like the following to a copied manifest, substituting the model's installed tag. The model method uses one bounded inference call per case and view. Inspect the per-case prompt and model metadata hashes, recorded usage and any operational failures when interpreting the results.

```json
{
  "name": "local_whole_trace",
  "method": "single_call",
  "options": {"model": "your-local-model:tag", "port": 11434, "timeout": 60}
}
```

A paired comparison references the declared condition names, for example `{"left":["P0","constraints"],"right":["P0","local_whole_trace"]}`. The 147-run suite covers deterministic methods. A separate development pilot records real local-model calls, including rejected outputs. [Local model pilot](local-model-pilot.md)

The next-phase comparison freezes task groups and source hashes, reruns the earlier development conditions with field selection, and tests the frozen method against the default investigator. [Held-out evaluation](heldout-comparison.md)

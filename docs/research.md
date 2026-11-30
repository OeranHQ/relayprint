# Research and evaluation

Use the bundled deterministic evaluation for everyday development. The local-model experiments are separate and require installed weights and, for Who & When, the pinned upstream checkout. Default app startup and the bundled regression suite use only the included examples.

## Results and reproduction

| Study | What it measures | Where to start |
| --- | --- | --- |
| Synthetic development | Rules, coverage, and behavior when evidence is hidden or a mistake was corrected | [Evaluation guide](evaluation.md) · [Recorded results](../results/synthetic-development.json) |
| Who & When adapter | Import compatibility, source pointers, and label mapping | [Import audit and pinned revision](import-audit.md) |
| Local model and citation reliability | Whether references resolve to visible records, and how often a supported origin is named | [Initial pilot](local-model-pilot.md) · [Held-out comparison](heldout-comparison.md) |
| First-failure localization | Exact agent and turn agreement across trace lengths | [First-failure evaluation](first-failure.md) |
| Backtracking across handoffs | Long-trace retrieval, operational coverage, and attribution | [Backtrace evaluation](handoff-backtrace.md) |
| Picking the step within a handoff | Selection after automatic retrieval and when a handoff is supplied | [Handoff selection evaluation](handoff-step-selection.md) · [Recorded comparison](../results/handoff-steps-comparison.json) |

The default rules matched all four injected origins in the full synthetic view and named no origin on the three controls. The latest long-trace comparison found **0/8** exact matches for either experimental method. With a label-containing handoff supplied, both scored **0/6**. Exact citation checks and benchmark agreement answer different questions. A citation can resolve to the correct passage while the attribution is wrong.

## Working with recorded experiments

The repository includes synthetic source traces, manifests, split locks, and recorded results. Third-party trace files, private manifests with their source labels, and model weights are acquired separately. Each study describes the revision, visibility profile, and scoring unit it used.

Historical tables are observations from the recorded runs. For an exact historical rerun, use the implementation hashes and runtime recorded in the report along with the matching sources and model. The reproduction commands can run the same experiment design against a current checkout. Use new output paths to keep the historical results intact.

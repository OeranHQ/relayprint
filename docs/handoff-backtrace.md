# Following a failure across agent handoffs

## Why the six prior attributions missed

All six cases were hand-crafted Who & When conversations. In each case the program correctly resolved the actor recorded on the event it chose. The diagnostic error was choosing the wrong event. Four predictions were earlier than the benchmark step and two were later. These findings compare the saved prior explanations and exact records to the authors' step, actor and mistake rationale. They describe the visible decision error; model-internal reasoning was unavailable.

| Case | Prior candidate → published label (zero-based turn) | What went wrong |
| --- | --- | --- |
| 10, supermarket search | WebSurfer 31 → Orchestrator 9 | The model treated a failed site lookup as proof of a mistaken domain assumption. The earlier assessment had already accepted a partial supermarket list and moved on to prices. A DNS error alone cannot establish that the domain does not exist. |
| 5, identifying a lyric | Orchestrator 3 → WebSurfer 12 | The cited instruction asked the worker to verify the album. The model attributed a specific, disputed song identification to that instruction. The annotation concerns the later search return, whose visible OCR did not provide the needed lyric. |
| 31, gym search | WebSurfer 4 → Orchestrator 9 | The model questioned the address lookup. The published issue is the coordinator moving from an incomplete list to checking individual gyms. The earlier search and the later acceptance concern different requirements. |
| 19, management appointments | WebSurfer 12 → Orchestrator 50 | The model treated the early year selection as the error and introduced an unsupported alternative IPO year. The annotation instead identifies abandoning a later, potentially useful year-filter interaction before the worker could complete it. |
| 37, identifying an animal | Orchestrator 3 → WebSurfer 4 | The instruction explicitly allowed that the numbered item could be a species. The model read that as a mistaken assumption. The annotator assigned the problem to the subsequent query's omission of the requested source. |
| 2, filtering a TV series list | Orchestrator 9 → WebSurfer 4 | The chosen turn instructs the worker to retry with the season constraint. The annotation concerns the earlier broad retrieval that failed to satisfy the requested filters. Blaming the retry reverses the direction of that handoff. |

Three predictions named the coordinator when the label named the browsing worker, and three made the reverse mistake. A blanket preference for either actor would improve agent-only agreement on some examples while leaving the decisive-step question unanswered. The prior method screened each window for potentially bad turns, combined the nominees, and asked for an independent witness. A witness could be a much earlier requirement, a mere repetition or an unrelated later failure. The final selection did not require tracing the same unresolved requirement through a sequence of decisions. [Prior phase and results](first-failure.md)

### Did the labelled event reach final review?

The saved baseline results retained nominee counts. To check *which* turns were nominated, the evaluator replayed the seven original windows containing a published step. It used the pinned local model, unchanged visible P0 records, original screening prompt, original grammar, seed and window bounds. Gold was used to locate windows for this diagnostic only. No labels entered the requests. The table describes replayed shortlist membership; the original nominations were not logged.

| Case | Label eligible | Nominated on replay | Implication |
| --- | --- | --- | --- |
| 10 | Yes | No | The scanner favored the retrievals at 4 and 8 and missed the acceptance at 9. |
| 5 | Yes | Yes | The OCR return at 12 was available to a reproduced shortlist. The recorded verdict favored an earlier instruction. |
| 31 | Yes | Yes | Both the address lookup at 4 and the labelled decision at 9 were nominated. The recorded verdict chose the lookup. |
| 19 | Yes | No | Neither overlapping window selected the replan at 50. |
| 37 | Yes | No | The request at 3 was nominated, while its execution at 4 was omitted. |
| 2 | Yes | No | The scanner selected later turns 9 and 11 and missed the deficient return at 4. |

On replay four errors occurred before final adjudication could choose the label as an origin. In two cases the correct step survived screening, so improving nomination alone would leave an ownership problem. [Per-window replay results](../results/backtrace-screen-audit.json)

## Revised investigator

The optional `backtrace` method starts with an observed downstream shortfall. A compact ledger distinguishes instructions, browser actions and returns, assessments, plan changes and ordinary messages. It extracts source-addressable spans from visible text, including lookup actions and assessment reasons, and skips navigation-only speaker announcements. The model can decline to identify a shortfall.

Starting from that anchor, the investigator searches preceding turns for explicit dependencies, adjacent handoffs, early mentions, and terms shared with the task or unresolved requirement. A maximum of three backwards moves bounds cost and guarantees termination. The method also reconstructs neighboring instruction/return/follow-up groups across the transcript. It checks the named recipient before pairing a reply and retains the sender’s immediate change of plan after an assessment. An empty OCR marker can be cited at its exact location. An exchange review compares what the instruction required with what the worker returned and what the sender accepted or did next. For a selected exchange the final decision is restricted to an eligible owner in that group at or before the downstream anchor. When no exchange is selected it considers the walked path and neighboring actors. Inferred links retain their proposed reasons in the investigation JSON. It must cite the event that performed the suspected mistake and a later event demonstrating its consequence. If that evidence is unavailable it can abstain. Source order and textual overlap are retrieval signals; causal links remain hypotheses.

For up to 12 turns, and for structured entity/write workflows, the method delegates to the existing first-failure investigator. For long transcripts the cap is 320 visible turns, 12,000 prompt bytes per request and 400 generated tokens per call. For large traces the opening ledger samples the beginning, end and interior plus task-relevant turns. Earlier records remain eligible for retrieval. The compression and bounded search can omit decisive evidence.

## Fresh long-trace comparison

The sample was selected before either method's fresh results were inspected. Every task group exposed in the previous detailed audits, development runs and both earlier held-out rounds was excluded. Grouping used transitive matches on original question ID or normalized question text. Among eligible groups, seeded path ranking selected four with 20–49 turns and four with at least 50. The selected lengths were 28, 32, 32, 44, 91, 95, 121 and 129. This is a small, deliberately length-stratified sample. All eight belong to the hand-crafted family.

Both methods receive P0 views of the same source bytes. No reference answers or author rationales enter model input. The baseline runs from a frozen local copy of the prior implementation. The endpoint requires an exact match to both the published actor and original turn. Abstentions and operational failures remain in the denominator. The study also reports actor-only agreement, earlier and later predictions, distance on answered cases and inference cost. [Frozen split](../examples/evaluation/backtrace-split.json)

On a development-only replay of the six former misses, an intermediate version abstained six times. Three runs stopped at the downstream-anchor decision. Three reviewed a handoff and then abstained. The frozen version also checks named recipients, retains immediate changes of plan and prioritizes the empty OCR marker. The fresh comparison evaluates that version. [Intermediate development results](../results/backtrace-development.json)

### Results

The revised method completed all eight traces and matched **0/8** published agent-and-step labels. The prior method matched **1/8**. Agent-only agreement fell from **3/8** to **1/8**. The revised method remains opt-in. [Paired metrics](../results/backtrace-long-comparison.json) · [Prior results](../results/backtrace-long-prior.json) · [Revised results](../results/backtrace-long-revised.json)

| Measure on the same eight tasks | Prior first-failure method | Backtrace |
| --- | ---: | ---: |
| Correct first agent and step | 1 | 0 |
| Correct agent | 3 | 1 |
| Named an origin | 4 | 2 |
| Abstained | 1 | 6 |
| Stopped at an input limit | 3 | 0 |
| Local inference calls | 51 | 36 |
| Reported input / output tokens | 118,030 / 1,438 | 71,656 / 2,591 |

The three input-limit failures occurred on the longer stratum. Across its four tasks (91–129 turns), the prior method named one origin and backtrace named two. Each identified one correct agent. Neither recovered an exact step. On the four traces of 28–44 turns, the prior method had its one exact match and backtrace abstained on all four. The paired difference in exact agreement was −12.5 percentage points. A task-bootstrap interval over these eight selected groups was −37.5 to 0 points. The small sample and single conversation family limit what that interval can tell us about other traces.

### Where the backward search lost the origin

Two runs stopped without choosing a downstream anchor. In the six that did, none of the backward walks visited the published turn. The separate handoff review recovered a group containing the published turn on two cases. A case-by-case check distinguishes a failure to retrieve the right exchange from a failure to choose its owner. Turns are zero-based.

| Case (turns) | Published origin | Prior prediction | Backtrace prediction | What backtrace reviewed |
| --- | --- | --- | --- | --- |
| 42 (32) | Orchestrator 29 | Abstained | Abstained | Anchored at 13, too early for the published origin. |
| 28 (32) | WebSurfer 8 | Orchestrator 9 | Abstained | Recovered handoff 6/8/9 but did not commit to an owner. |
| 53 (28) | Assistant 24 | Assistant 24 | Abstained | Anchored at 20, excluding the prior method’s correct answer. |
| 35 (44) | WebSurfer 12 | WebSurfer 28 | Abstained | Found no downstream anchor. |
| 36 (91) | Orchestrator 9 | Input limit | Orchestrator 6 | From anchor 88, recovered handoff 6/8/9. Blamed the directive at 6. The published mistake was accepting a partial movie list at 9. |
| 56 (129) | WebSurfer 4 | Input limit | Assistant 123 | Backtracked from 128 to 96. The selected handoff was 121/123/124. The explanation blamed the coordinator's instruction while the cited origin belonged to its recipient. |
| 30 (121) | Assistant 82 | Input limit | Abstained | Walked from 120 to 113 and selected a separate handoff around 49–53. |
| 9 (95) | Orchestrator 25 | Orchestrator 28 | Abstained | Found no downstream anchor. |

All four cited excerpts across the two revised findings matched their exact offsets in the original source. Each origin belonged to the reported actor and each witness came later. In case 56 those checks passed even though the explanation assigned responsibility to a different participant. The observed gains were input coverage and fewer model calls. Longer backward walks and valid quotations alone did not establish the first consequential decision.

## Running the comparison locally

Use an existing local Who & When Git checkout containing revision `1bcbbd96ba563400cededae6189833b8ea59dcae` and installed Qwen3 8B weights. The recorded runs used Ollama on 127.0.0.1 port 11543 with cloud features disabled. From the project root, supply a new output directory for the private trace copies and scoring labels.

```sh
python3 examples/evaluation/prepare_backtrace.py /path/to/local/checkout ./private-long --port 11543
python3 -m forensics evaluate ./private-long/first_failure.json -o ./private-long/prior-results.json
python3 -m forensics evaluate ./private-long/backtrace.json -o ./private-long/revised-results.json
python3 examples/evaluation/compare_backtrace.py examples/evaluation/backtrace-split.json ./private-long ./private-long/prior-results.json ./private-long/revised-results.json
```

For a single analyst investigation, the JSON output includes exact evidence spans, the downstream anchor and proposed backward links for supported hypotheses.

```sh
python3 -m forensics investigate ./private-long/Hand-Crafted-42.json --method backtrace --model qwen3:8b --model-port 11543 --output-format json
```

To replay the six historical screening decisions, use the earlier phase's private 20-task manifest. The script submits the same screening windows containing the published turns and records which nominees survive.

```sh
python3 examples/evaluation/audit_backtrace_misses.py ./private-pilot/manifest.json results/first-failure-heldout.json --port 11543
```

[Method and script hashes](../examples/evaluation/backtrace-method-lock.json)

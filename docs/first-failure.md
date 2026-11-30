# First-failure attribution on longer traces

The optional `first_failure` investigator follows a suspected mistake back to a concrete source turn and seeks a second record connecting it to the task or outcome. It returns the actor recorded on the selected event. Both citations are checked against the selected evidence view. Use `--output-format json` to inspect the origin, the corroborating record, the open evidence request and actual model usage.

```sh
python3 -m forensics investigate /path/to/trace.json --method first_failure --model qwen3:8b --model-port 11434
```

## How it handles long conversations

The investigator reviews up to 12 turns directly. On longer traces it scans chronological windows of 12 turns with two turns of overlap. Each scan can nominate two candidate turns. The final review includes all nominees, their immediate neighbors and the two ends of the trace. It asks which earlier claim, plan or action first introduced a consequential error, and considers evidence of recovery. A candidate must cite a substantive field and a different event. When the initial witness is missing or belongs to the same turn, one additional call challenges the proposed origin against the other visible events. The method can abstain.

Prompts use bounded verbatim excerpts. A long string can contribute its beginning, middle and end. The application verifies each excerpt using zero-based, end-exclusive character offsets into the original visible field. Interior text outside those spans can contain the decisive fact. Scanning stops at a maximum of 12 windows (122 turns); exceeding this limit is an operational failure accounted for in scoring. Each inference request is capped at 12,000 prompt bytes and 400 output tokens. The evaluator configured a 120-second limit per request. Model and evidence remain local. For structured tasks with an entity target and a recorded write, a conclusive result from the existing constraint checks takes precedence.

## Development checks

The initial prototype sometimes selected the annotated event but supplied two excerpts from that single turn. The corroboration step gives the model an opportunity to find an independent record while retaining abstention. On the two short public development cases the final method abstained. On a previously used 40-turn trace it named a later actor and step. On the three structured controls the final method found the injected lookup mismatch and correctly recognized the clean and repaired runs. These cases informed implementation and are excluded from the fresh evaluation. [Development outcomes](../results/first-failure-development.json)

## Frozen comparison

The comparison uses 20 distinct task groups from the previously cached Who & When Git revision. It excludes every group linked by original question ID or normalized question text to the prior detailed audit, development examples, or the 14 cases in the previous held-out experiment. The earlier corpus-wide parser audit covered all traces. Freshness applies to diagnosis and tuning here. Training-set overlap with the public benchmark is unknown.

All three methods see the P0 maximum-available view. The prior single-call investigator uses the byte-identical model module from the previous experiment lock. The third comparator is the default deterministic investigator. The revised method can spend more inference calls than the prior model. The short, within-budget stratum provides a comparison where the prior model can also accept the entire input.

The split was frozen before inference, including source checksums, code hashes and a fixed hash-ranking seed. A total of 57 source traces belonged to previously exposed groups and three had unresolved joint actor/step labels. We selected eight long traces (20 or more turns), four medium traces (13–19) and eight short traces within the prior model's budget (up to 12). The selection includes a 130-turn trace above the revised limit. Earlier/later mislocalization is measured only on answered cases. The primary endpoint requires both the published actor and the original step to match exactly. Budget rejections, other operational failures and abstentions all count as misses. [Pre-run lock](../examples/evaluation/first-failure-lock.json)

## Held-out results

The revised method matched the published agent and step in **4 of 20 tasks**. The prior single-call method matched zero. All four gains were on the eight short tasks that both methods could process. On the eight long traces, the revised method named six origins. All six named the wrong actor and step. The other two exceeded a budget. Long-trace processing coverage improved, but accurate long-trace localization remains unresolved.

| P0 investigator | Named origins | Correct agent | Correct agent and step | Operational failures | Model calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| Default rules | 0/20 | 0/20 | 0/20 | 0 | 0 |
| Prior single-call Qwen | 1/20 | 1/20 | 0/20 | 12 | 8 |
| Revised investigator | 13/20 | 5/20 | 4/20 | 2 | 71 |

| Length group | Original task groups | Prior exact | Revised exact | Revised origins named | Revised correct agent |
| --- | ---: | ---: | ---: | ---: | ---: |
| Short, within the prior budget | 8 | 0 | 4 | 5 | 4 |
| Medium, 13–19 turns | 4 | 0 | 0 | 2 | 1 |
| Long, 20–130 turns in this sample | 8 | 0 | 0 | 6 | 0 |

Nine of the 13 revised origin hypotheses missed the exact label. The median absolute step error among the six answered long cases was seven turns. On the 44-turn case, the model attributed the failure to WebSurfer's lookup at turn 31. The published label identifies the Orchestrator at turn 9. The cited lookup failure is visible; a failed DNS lookup alone cannot establish that the named domain does not exist or that this lookup was the first decisive mistake.

The prior model rejected all 12 medium and long inputs. The revised method rejected the 130-turn trace at intake. On the 93-turn trace it completed ten screening calls and nominated 19 candidates, then exceeded the final review's input limit. Both failures remain in the denominator.

The paired exact-match difference was +20 percentage points on the selected mix, with a task-bootstrap percentile interval of +5 to +40 points. This deliberately stratified sample and the markedly different inference costs limit generalization. The revised run consumed 163,451 input and 3,644 output tokens across 71 calls; the prior model consumed 16,928 input and 895 output tokens across eight. In the short stratum alone the methods used nine and eight calls, respectively.

All 26 origin and witness references in the 13 revised hypotheses were independently re-resolved against their original P0 records, including excerpt offsets. That verifies the evidence locations. The labels and the error analysis show the remaining gap in interpreting first cause. The method remains an opt-in research mode. [Detailed results](../results/first-failure-heldout.json) · [Length-stratified metrics](../results/first-failure-summary.json)

## Reproduce locally

With the pinned Git revision already present locally and Ollama serving installed Qwen3 8B weights, run the following from the project root. The experiment used loopback port 11543. The preparation command creates a new directory containing private source bytes and evaluator-only labels. Set a different port if needed; that changes the manifest hash.

```sh
python3 examples/evaluation/prepare_first_failure.py /path/to/local/checkout ./private-pilot --port 11543
python3 -m forensics evaluate ./private-pilot/manifest.json -o first-failure-results.json
python3 examples/evaluation/summarize_first_failure.py ./private-pilot/manifest.json first-failure-results.json
python3 -m unittest discover -v
```

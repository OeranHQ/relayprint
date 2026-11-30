# Selecting the first failing step within a handoff

The previous round found the published turn inside two reviewed exchanges. Both exchanges contained turns 6, 8 and 9, but the benchmark assigned responsibility to different members.

| Development case | Evidence available to the investigator | Published step | Earlier backtrace |
| --- | --- | --- | --- |
| 28, accessible bar | Turn 6 requested a mapping service and accessibility information. The worker searched the general web at 8. At 9 the coordinator treated the list as accessible and requested distances. The brief benchmark rationale calls the search result wrong. The records do not independently establish the closest accessible bar. | WebSurfer 8 | Abstained |
| 36, movie list | Turn 6 explicitly requested the full list with ratings and durations. At 8 the worker opened IMDb. The screenshot covered 18% of the page and the response also included structured metadata. At 9 the coordinator treated collection as complete and moved to availability. Viewport size alone cannot establish how much the metadata contained. | Orchestrator 9 | Orchestrator 6 |

## Investigator

The optional CLI method `handoff_steps` uses the same downstream anchor, reverse walk and exchange retrieval as `backtrace`. When an exchange is selected, two narrow source checks run first. A request for a mapping service followed by a general search page and later use of the listed results can identify the return. An explicit exhaustive-collection request, a partial viewport, a positive collection claim, and the immediate issuance of the proposed next instruction can identify the follow-up. These are interpretable heuristics. In particular, embedded page metadata can extend beyond the viewport. Otherwise the local model classifies the instruction, return, follow-up decision and immediate replan independently. The investigator chooses the earliest member classified as introducing a concrete defect. For a model-selected member, a second local call can decline or cite an exact excerpt owned by that member and a strictly later excerpt showing consequences. Source titles, hostnames and viewport descriptions give the selector evidence beyond search wording. Generated judgments about responsibility remain hypotheses.

## Study design

The eight new groups were selected from fourteen eligible long groups in the cached revision. The selection excludes the previous three held-out splits and prior development exposures using transitive question-ID and normalized-question matches. The sample has four traces of 20–49 turns and four of 50 or more. Both versions received the same P0 view and local Qwen3 8B model. The previous implementation ran from the snapshot whose hashes match the previous method lock. Identical model requests could reuse private local completions within this experiment. The reported call and token counts represent logical requests. Counts include cached requests.

The primary comparison covers all eight tasks. The conditional comparison counts tasks where the naturally selected exchange contained the published turn. A separate controlled diagnostic supplies both judges with the first reconstructed exchange containing the published turn, the last eligible indexed anchor and a neutral requirement. Only the evaluator uses the label to choose this group. This diagnostic measures selection given privileged retrieval and a different anchor. Its results are separate from end-to-end accuracy.

[Split](../examples/evaluation/handoff-step-split.json) · [Method hashes](../examples/evaluation/handoff-step-method-lock.json)

## Results

| Measure | Previous backtrace | Revised selector |
| --- | ---: | ---: |
| Correct agent and step on the two development cases | 0/2 | 2/2 |
| Correct agent and step on fresh traces | 0/8 | 0/8 |
| Correct agent on fresh traces | 0/8 | 0/8 |
| Named an origin on fresh traces | 0/8 | 1/8 |
| Abstentions on fresh traces | 8 | 7 |
| Operational failures | 0 | 0 |
| Logical model requests | 46 | 48 |

The source checks resolved the two examples that motivated them. The prior version abstained on the accessible-bar case and selected the instruction on the movie case. The revised version cited the worker's return and the coordinator's acceptance, respectively. These two cases were used for development. [Development replay](../results/handoff-steps-development-verified.json)

All eight fresh pairs had identical backward paths and selected groups. Only one of those groups contained its published origin. In that case (50), the revised judge marked all three members unclear and abstained. Its one blind prediction (case 15) blamed the coordinator at turn 121. The published origin was the browsing worker at turn 8. The single incorrect prediction and seven abstentions provide no evidence of an end-to-end accuracy gain. The new mode is available for analyst review. [Paired results](../results/handoff-steps-comparison.json) · [Previous case results](../results/handoff-steps-prior.json) · [Revised case results](../results/handoff-steps-heldout.json)

In the separate supplied-handoff diagnostic, six of the eight tasks had a reconstructed exchange containing the published turn. Each judge named one origin and abstained on five. Neither matched the exact step (0/6 each). Even with retrieval supplied, step selection remained unresolved outside the two development examples. [Supplied-handoff results](../results/handoff-steps-supplied.json)

## Local reproduction

Start an installed Ollama instance on loopback with Qwen3 8B available and cloud features disabled. From the project root, use a new private directory and the existing Who & When checkout.

```sh
python3 examples/evaluation/prepare_handoff_steps.py /path/to/local/checkout ./private-long --port 11543
python3 -m forensics evaluate ./private-long/backtrace.json -o ./private-long/prior.json
python3 -m forensics evaluate ./private-long/handoff_steps.json -o ./private-long/revised.json
python3 examples/evaluation/compare_backtrace.py examples/evaluation/handoff-step-split.json ./private-long ./private-long/prior.json ./private-long/revised.json
python3 examples/evaluation/check_handoff_selection.py ./private-long/handoff_steps.json ./private-long/controlled.json
python3 -m forensics investigate /path/to/trace.json --method handoff_steps --model qwen3:8b --model-port 11543 --output-format json
```

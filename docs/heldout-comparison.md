# Local citation reliability and Who & When comparison

## What changed

The model selects the primary field supporting one finding and up to two additional fields. The adapter builds the menu after applying the selected evidence profile. Each entry identifies a visible event and a scalar field, such as the text of a planner's message. The application fills in the exact typed value from that field and validates the resulting citation against the view. An unknown selection fails validation. An empty view yields an abstention without inference.

The primary selection identifies the focal event, and one model decision determines both the status and the role of the finding. This removes two points where the previous protocol relied on the model to maintain consistency. The new baseline returns one principal finding per investigation. It can cite an entire transcript turn. Determining whether that turn supports a causal interpretation still requires review.

## Matched development check

The previous experiments used six generations across three development cases. The original protocol produced one valid report, three validation failures and two output-limit failures. The field-selection protocol produced six valid reports with eleven exact citations, using the same local model, evidence profiles, token budgets and one-call limit. The revised model selected no origin on these six conditions. The change improved report acceptance on this small development set. [Synthetic rerun](../results/citation-development-support.json) · [Public development rerun](../results/citation-development-public.json) · [Original results](local-model-pilot.md)

## Held-out design

The dataset was the previously cached Git revision `1bcbbd96ba563400cededae6189833b8ea59dcae`. We grouped traces when they shared a question ID or normalized question text, including transitive matches. We excluded 36 traces in groups used for previous development, detailed import audits or label spot checks. The previous whole-corpus import audit exercised parsing on every trace. Held-out status here concerns diagnosis and model development. We cannot determine whether these public traces occurred in Qwen's pretraining.

Three additional traces had unusable joint actor-and-step labels. Among the remaining 145, 57 fit the P3 prompt budget. We ranked source paths by a fixed salted SHA-256 and took at most one trace per group. Sampling strata used source family and P3 budget eligibility. The resulting 14 distinct tasks comprised ten within-budget examples and four over-budget examples. This deliberately includes operational failures and overrepresents short traces. Corpus-wide accuracy cannot be inferred from this sample.

P3 (messages) was the primary comparison. P0 (maximum available) was the secondary comparison on the same tasks. Both investigators received the same selected view in each pair. The deterministic investigator ran its shipped constraint rules. Qwen ran locally through Ollama with temperature and seed zero, a 16,384-token context, a 12,000-byte input cap, a 1,536-token output cap, a 120-second timeout, and zero retries. Oversized inputs were counted as failures and skipped before inference. The evaluator alone accessed the benchmark labels.

A joint exact match requires the first candidate origin to match both the published actor and the original step. Coverage counts named origins. A boundary finding may contain useful analysis while leaving origin attribution unresolved. A valid report passes output and citation validation. Citation counts measure references whose event, field and typed value were checked; they do not measure whether the selected records explain the failure. The shipped result files omit raw transcripts. [Pre-run case and implementation lock](../examples/evaluation/heldout-lock.json)

## Held-out results

| Profile and investigator | Valid reports / 14 | Reports with citations | Exact field references | Budget rejections | Named origins | Correct actor and step |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| P3 messages, default | 14 | 0 | 0 | 0 | 0 | 0 |
| P3 messages, Qwen | 10 | 10 | 21 | 4 | 0 | 0 |
| P0 maximum available, default | 14 | 0 | 0 | 0 | 0 | 0 |
| P0 maximum available, Qwen | 8 | 8 | 17 | 6 | 0 | 0 |

All 18 model generations passed validation. The ten budget rejections occurred before inference. Across the two views the model used 41,863 input and 2,174 output tokens. The profiles are paired measurements of the same 14 tasks. On ten tasks, the projected model input differed only in its profile label.

On the primary P3 comparison Qwen reported five visible contributions with unresolved origins, three cases with no supported failure, and two with insufficient evidence. The default investigator abstained on all 14 transcripts. Both had zero coverage for named origins. Both scored 0/14 for exact actor and step on each profile. The paired difference was zero on every task, so a bootstrap interval degenerates to zero and adds no evidence about relative accuracy in the wider population. [Per-case results and citation locators](../results/who-when-heldout-v1.json)

## Do the cited turns support the prose?

Before viewing the held-out scores, we selected the first two within-budget P3 tasks from each family in manifest order for a qualitative check. Four additional local replays returned the same statuses and citation locators as the scored runs. We reviewed the replayed claims against the cited text, without using the reference answers to judge support. This was a single Codex review, without independent human adjudication.

| Source case | Assessment of the cited evidence |
| --- | --- |
| Algorithm-Generated 81 | The cited turn shows a correct feet-to-yards calculation and a request for verification. The heading calling it a conversion error goes beyond that evidence. |
| Algorithm-Generated 54 | The trace records a reported enrollment figure and a request to verify it. The cited turns do not establish the model's claim that retrieval and verification succeeded. |
| Hand-Crafted 34 | The cited search record contains a final answer without establishing the requested contributor-name link. It supports the bounded observation about missing corroboration. |
| Hand-Crafted 32 | The cited turn shows a search-results page and generic resource links. It supports the observation that this step supplied no direct link to the requested dated files. |

Two findings had bounded factual support and two overstated what the citations established. These examples illustrate how a reviewer can use a mechanically exact citation to challenge a diagnosis. The four replay calls are excluded from the scored inference totals.

## Reproduction

From the project directory, point the preparation command at an existing local checkout containing the pinned Git objects. The destination must be new. Set the port to your locally running, cloud-disabled Ollama service with the installed model `qwen3:8b`. The recorded run used port 11543. A different port changes the manifest hash.

```sh
python3 examples/evaluation/prepare_heldout.py /path/to/local/checkout ./private-pilot --port 11543
python3 -m forensics evaluate ./private-pilot/manifest.json -o heldout-results.json
python3 -m unittest discover -v
```

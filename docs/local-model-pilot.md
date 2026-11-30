# Local model development pilot

The optional single-call method was exercised on a fictional support case and two public Who & When transcripts. The deterministic investigator saw the same logging profile in each comparison. The model ran via Ollama 0.30.10 on loopback, with cloud inference disabled. The model tag was `qwen3:8b` and the local model manifest SHA-256 was `500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41`.

Each model condition allowed one generation, a 16,384-token context, at most 12,000 prompt bytes, and 1,536 generated tokens. Temperature and seed were zero, the deadline was 120 seconds, and retries were disabled. Each saved row includes actual usage, elapsed time, validation outcome, and the prompt, schema and model metadata hashes. A response must cite exact visible scalar values and give a status consistent with its findings.

## Fictional order mismatch

With P0 the deterministic method identified the retriever at e3. With P1 it reported insufficient evidence. Qwen returned an invalid diagnosis in both conditions. An exploratory run on P1 illustrated one failure mode: the model labeled task initiation as an origin while also reporting insufficient evidence. The validator rejected the combination. The final prompt clarified the meaning of an origin and the status rules. Its two generations still failed validation. P0 used 830 input and 571 output tokens. P1 used 506 input and 297 output tokens. Both completed within their budgets. [Final measured run](../results/local-model-pilot.json)

To repeat the synthetic pilot, use an installed, locally served copy of the model. The supplied manifest points at the loopback port used for the experiment. Set the port in a copy of the manifest if your Ollama instance uses the default 11434. Keep the copy next to the original so the relative case paths resolve.

```sh
python3 -m forensics evaluate examples/evaluation/local-model-pilot.json -o local-model-results.json
```

## Public transcripts

The selection used the smallest file by byte count in each of the two upstream trace families. Both published step indexes were in range and the labelled actor matched the indexed speaker. A size-selected sample of two is useful for exercising the integration with real source formats. Its scores cannot estimate performance on the whole benchmark. The support workflow rules require structured task and write evidence that conversational transcripts may omit.

To reproduce the input selection, prepare a local checkout at the revision in the import audit. The preparation script reads its Git objects, writes two private input files and creates an evaluator-only manifest in a new directory. The app distribution includes the script and aggregate/per-condition measurements. [Pinned data and acquisition instructions](import-audit.md)

```sh
python3 examples/evaluation/prepare_public_pilot.py /path/to/upstream-checkout ./private-pilot --port 11434
python3 -m forensics evaluate ./private-pilot/manifest.json -o public-pilot-results.json
```

| Transcript | View | Local model outcome | Input / output tokens |
| --- | --- | --- | --- |
| Hand-Crafted 24 | P0 | Output failed validation | 2,241 / 425 |
| Hand-Crafted 24 | P3 | Valid abstention | 836 / 65 |
| Algorithm-Generated 47 | P0 | Output token limit reached | 1,637 / 1,536 |
| Algorithm-Generated 47 | P3 | Output token limit reached | 1,637 / 1,536 |

The deterministic method abstained on all four public conditions. Across the six model calls in the two final pilots, one produced a validated abstention, three failed output validation and two exhausted the generation budget. Neither method identified a labelled origin on the public sample. This pilot supports using the deterministic method for the starter workflow and keeping the model method experimental. [Per-condition results](../results/public-short-pilot.json)

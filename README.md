# Agent Forensics

Agent Forensics is a local investigation workbench for multi-agent AI workflows. Import a recorded run, follow agent handoffs and tool calls, and inspect the exact records behind a finding. Change the evidence view to see what the available records support, then save an analyst review and export it as text or JSON.

## Run locally

Use Python 3.9 or later. From the project directory, run:

```sh
python3 -m forensics serve
```

Open [the case workspace](http://127.0.0.1:8765). The browser demo, default investigator, and case storage use Python's standard library and SQLite. They run offline without npm, Ollama, or an API key. The server binds to loopback. Stop it with Ctrl+C.

## Try the starter case

1. Open **Delivery note update** and select **P0 · Maximum available**. The task requests order `ORD-2041`. The lookup returns `ORD-2047`, which the planner passes to the executor.
2. Select **e3 · data.entity** in the first finding to inspect the quoted field and its source pointer.
3. Under **Service visibility**, hide `order_lookup`. The downstream mismatch is still visible, and the report identifies which missing lookup records would help explain it.
4. Switch to **P1 · Boundary only** to see how much the investigator can establish from boundary records. Save a decision under **Human review**, then use **Export report** to download that view and its review history.

Use **Import trace** to load a native JSON, JSONL, or individual Who & When file. The limit is 4 MiB and 2,000 events per file. The default case library is `.forensics/`. To use an isolated library, pass `--data-dir .scratch/demo`. Add `--no-demo` to start without example cases. [Input formats and evidence profiles](docs/input.md) · [Case storage and architecture](docs/architecture.md)

## Use the command line

```sh
python3 -m forensics investigate examples/order-mismatch.json
python3 -m forensics locate examples/order-mismatch.json ev-0002 --profile P1
python3 -m forensics --help
```

The default investigator checks structured evidence for issues such as wrong-entity writes, missing approval support, and unsupported completion claims. It can abstain when the evidence is incomplete. Optional local-model methods are available through the CLI. In the latest comparison, both long-trace methods matched **0 of 8** published agent-and-step pairs. The browser workbench supports human-led investigation and review. [Research results and reproduction](docs/research.md)

## Contribute

Start with the contributor guide for setup, first tasks, and review expectations. The architecture map shows where to make changes. For a baseline check, run `python3 -m unittest discover -q` from the project directory. [Contributor guide](CONTRIBUTING.md) · [Architecture](docs/architecture.md)

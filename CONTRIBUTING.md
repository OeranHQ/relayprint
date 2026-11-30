# Contributing to Agent Forensics

## Get a working baseline

Work from the project root of your checkout or a local copy. Python 3.9 or later is enough for the app, tests, and bundled evaluation. The browser regression has an optional Node.js setup below.

```sh
python3 --version
python3 -m unittest discover -q
mkdir -p .scratch
python3 -m forensics evaluate examples/evaluation/manifest.json -o .scratch/synthetic-results.json
python3 -m forensics serve --data-dir .scratch/demo
```

The full test suite opens an ephemeral server on `127.0.0.1`. The evaluation runs 147 conditions using bundled fictional traces and zero model calls. Treat `results/synthetic-development.json` as a recorded reference. Whole-file hashes and Python-version metadata can differ, so compare the condition scores and concrete case outcomes. Open the URL printed by `serve`, follow the starter case, and stop the server with Ctrl+C. If the usual port is busy, pass `--port 0` to select a free one. [Starter walkthrough](README.md#try-the-starter-case) · [Evaluation guide](docs/evaluation.md)

## Find your first change

| Area | Start here | What to verify |
| --- | --- | --- |
| Add or correct a trace adapter | [Evidence module](forensics/evidence.py) · [Input contract](docs/input.md) | Source indexes, stable event IDs, and the fields visible under each profile. |
| Improve a diagnosis | [Rules and citation validator](forensics/diagnosis.py) · [Diagnosis tests](tests/test_diagnosis.py) | An injected fault, a corrected run, and an incomplete view that may require abstaining. |
| Improve the analyst workbench | [Browser code](forensics/static/app.js) · [HTTP and storage tests](tests/test_workspace.py) | The affected browser action, including review or export if it touches an investigation. |
| Improve an experiment or local model | [Evaluator](forensics/evaluation.py) · [Research index](docs/research.md) | Task grouping, exact actor-and-step scoring, and missing or failed predictions in the denominator. |
| Add a sample or improve documentation | [Bundled examples](examples) · [Fixture generator](examples/evaluation/build_fixtures.py) | Reproduce the scenario using fictional data and run any commands you change. |

A good first contribution is a small fictional trace and a regression check for one observed failure. For a bug report, include the command or browser action, selected evidence profile and service mask, expected result, actual result, and a minimal synthetic reproducer.

## Run the relevant checks

Run a focused test module during development and the full suite before asking for review.

```sh
python3 -m unittest -v tests.test_evidence tests.test_diagnosis
python3 -m unittest -v tests.test_workspace
python3 -m unittest discover -q
```

For UI changes, run the browser regression. The commands below use a POSIX shell and Node.js 18 or later. The first install may download Playwright and Chromium. Runtime checks use a separately created temporary case library and a loopback server.

```sh
npm install --prefix .scratch/browser playwright@1.61.1
node .scratch/browser/node_modules/playwright/cli.js install chromium
NODE_PATH="$PWD/.scratch/browser/node_modules" node tests/browser.cjs
```

If Playwright is already installed, set `NODE_PATH` to its parent `node_modules` directory and run `node tests/browser.cjs`. Use `CHROMIUM` to supply a compatible installed browser executable, or `PYTHON` to select the Python executable used by the browser test. Set `SCREENSHOT_DIR` to an **existing** directory to save desktop and mobile screenshots. The normal Python tests mock model calls. The research guides describe optional runs that require installed local Ollama weights and separately acquired benchmark traces. [Research index](docs/research.md)

## Prepare a change for review

- Keep each patch scoped to one problem. Describe the behavior change, the reason, and the checks you ran. Include screenshots for visible UI changes.
- Keep source provenance and citation validation intact. Match each quote against the selected evidence view. Record missing evidence explicitly and keep evaluator labels outside the investigator's input.
- Use fictional or approved shareable examples in patches and discussions. Keep case libraries, private traces, unreviewed exports, and model caches in local storage. An evidence profile limits what the investigator sees, while the acquired file still contains its original bytes.
- For changed fixtures, regenerate the source files and manifest together. For a new benchmark, preserve the method versions, split and source hashes, group related traces by original task, and freeze the test set before tuning. Keep recorded results traceable to the run that produced them. [Evaluation guide](docs/evaluation.md)

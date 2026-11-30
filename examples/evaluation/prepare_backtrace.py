"""Prepare two paired local manifests for fresh long transcripts."""

import argparse
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

from prepare_heldout import EXPOSED, REVISION
from prepare_first_failure import sha
from forensics import evidence

SEED = "handoff-backtrace-long-v1"
HERE = Path(__file__).resolve().parent
PRIOR = [HERE / "heldout-lock.json", HERE / "first-failure-lock.json"]


def prepare(repo, directory, port, *, seed=SEED, prior=PRIOR, methods=("first_failure", "backtrace")):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(repo), *args])

    parent = {}

    def group(node):
        parent.setdefault(node, node)
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    exposed = {c["source"] for lock in prior for c in json.loads(lock.read_bytes())["cases"]}
    records = []
    for source in git("ls-tree", "-r", "--name-only", REVISION, "Who&When").decode().splitlines():
        if not source.endswith(".json"):
            continue
        _, family, filename = source.split("/")
        raw = git("show", REVISION + ":" + source)
        data = json.loads(raw)
        qid = "id:" + str(data["question_ID"]).strip()
        question = " ".join(re.findall(r"\w+", data["question"].casefold()))
        a, b = sorted((group(qid), group("question:" + sha(question.encode()))))
        parent[b] = a
        if int(filename[:-5]) in EXPOSED[family]:
            exposed.add(source)
        records.append((source, family + "-" + filename, qid, raw, data))
    excluded = {group(qid) for source, _, qid, _, _ in records if source in exposed}
    counts = Counter()
    pools = {"20-49": [], "50+": []}
    used = set()
    for source, name, qid, raw, data in sorted(records, key=lambda x: sha((seed + x[0]).encode())):
        cluster = group(qid)
        if cluster in excluded:
            counts["exposed"] += 1
            continue
        if len(data["history"]) < 20:
            counts["shorter_than_20"] += 1
            continue
        events = evidence.normalize(raw)["events"]
        try:
            idx = int(data["mistake_step"])
        except (TypeError, ValueError):
            idx = -1
        if not 0 <= idx < len(events) or events[idx]["agent"] != data["mistake_agent"]:
            counts["unresolved_gold"] += 1
            continue
        if cluster in used:
            counts["duplicate_group"] += 1
            continue
        used.add(cluster)
        band = "50+" if len(events) >= 50 else "20-49"
        case = {
            "id": name[:-5],
            "source": source,
            "path": name,
            "format": "who_when",
            "sha256": sha(raw),
            "group": sha(cluster.encode()),
            "turns": len(events),
            "band": band,
            "gold": {"event_id": "turn-" + str(idx), "agent": data["mistake_agent"]},
        }
        pools[band].append((case, raw))
    selected = [item for pool in pools.values() for item in pool[:4]]
    remainder = sorted(
        [item for pool in pools.values() for item in pool[4:]],
        key=lambda item: sha((seed + item[0]["source"]).encode()),
    )
    selected.extend(remainder[: max(0, 8 - len(selected))])
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    for case, raw in selected:
        (directory / case["path"]).write_bytes(raw)
    lock = {
        "experiment_id": seed,
        "revision": REVISION,
        "prior_locks": {p.name: sha(p.read_bytes()) for p in prior},
        "counts": dict(counts),
        "eligible_groups": {k: len(v) for k, v in pools.items()},
        "cases": [{k: v for k, v in c.items() if k != "gold"} for c, _ in selected],
        "manifest_sha256": {},
    }
    for method in methods:
        data = {
            "schema_version": 1,
            "experiment_id": seed + "-" + method,
            "dataset_revision": REVISION,
            "profiles": ["P0"],
            "record_timing": True,
            "comparisons": [],
            "bootstrap": {"seed": 2401, "samples": 2000},
            "methods": [
                {
                    "name": method,
                    "method": method,
                    "options": {"model": "qwen3:8b", "port": port, "timeout": 120},
                }
            ],
            "cases": [c for c, _ in selected],
        }
        path = directory / (method + ".json")
        path.write_text(json.dumps(data, indent=2) + "\n")
        lock["manifest_sha256"][method] = sha(path.read_bytes())
    (directory / "split.json").write_text(json.dumps(lock, indent=2) + "\n")
    print("Fresh groups:", len(selected), "; lengths:", [c["turns"] for c, _ in selected])


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("checkout", type=Path)
    args.add_argument("destination", type=Path)
    args.add_argument("--port", type=int, default=11434)
    options = args.parse_args()
    prepare(options.checkout, options.destination, options.port)

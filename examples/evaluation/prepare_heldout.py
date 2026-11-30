"""Freeze a local Who & When comparison from an already acquired Git revision."""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from forensics import evidence, model
from prepare_public_pilot import REVISION

# Includes the import-audit sample, model development pilots and earlier label spot checks.
EXPOSED = {
    "Hand-Crafted": {1, 6, 7, 14, 20, 24, 26, 33, 39, 45, 52, 58},
    "Algorithm-Generated": {1, 15, 29, 43, 47, 57, 70, 84, 93, 98, 112, 126},
}
SEED = "citation-holdout-v1"
QUOTAS = {("Hand-Crafted", True): 4, ("Algorithm-Generated", True): 8,
          ("Hand-Crafted", False): 2, ("Algorithm-Generated", False): 2}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def prepare(repo, destination, port):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(repo), *args])

    # Merge transitive duplicates by either original question ID or normalized question.
    parent = {}
    def group(key):
        parent.setdefault(key, key)
        while parent[key] != key:
            key, parent[key] = parent[key], parent[parent[key]]
        return key

    records = []
    for source in git("ls-tree", "-r", "--name-only", REVISION, "Who&When").decode().splitlines():
        if not source.endswith(".json"):
            continue
        _, family, name = source.split("/")
        raw = git("show", REVISION + ":" + source)
        obj = json.loads(raw)
        question = " ".join(re.findall(r"\w+", obj["question"].casefold()))
        qid = "id:" + str(obj["question_ID"]).strip()
        text_key = "question:" + digest(question.encode())
        a, b = sorted((group(qid), group(text_key)))
        parent[b] = a
        records.append((source, family, int(name[:-5]), raw, qid, obj))
    excluded = {group(qid) for _, f, n, _, qid, _ in records if n in EXPOSED[f]}
    counts = Counter()
    selected = []
    used = set()
    strata = Counter()
    for source, family, n, raw, qid, obj in sorted(records, key=lambda row: digest((SEED + row[0]).encode())):
        cluster = group(qid)
        if cluster in excluded:
            counts["previously_exposed_group"] += 1
            continue
        norm = evidence.normalize(raw)
        try:
            step = int(obj["mistake_step"])
        except (TypeError, ValueError):
            step = -1
        if not (0 <= step < len(norm["events"])) or norm["events"][step]["agent"] != obj["mistake_agent"]:
            counts["unresolvable_joint_label"] += 1
            continue
        payload, _ = model._citation_input(evidence.build_view(norm, "P3"))
        messages = [{"role": "system", "content": model.PROMPT},
                    {"role": "user", "content": model._encoded(payload).decode()}]
        fits = len(model._encoded(messages)) <= model.PROMPT_BYTES
        counts["eligible_" + family + ("_within" if fits else "_over")] += 1
        if cluster in used or strata[family, fits] >= QUOTAS[family, fits]:
            continue
        used.add(cluster)
        strata[family, fits] += 1
        selected.append((source, family, n, raw, digest(cluster.encode()), step, obj["mistake_agent"], fits))
    destination.mkdir(mode=0o700, parents=True, exist_ok=False)
    cases = []
    for source, family, n, raw, cluster, step, agent, fits in selected:
        name = f"{family}-{n}"
        (destination / (name + ".json")).write_bytes(raw)
        cases.append({"id": name, "path": name + ".json", "source": source, "group": cluster,
                      "sha256": digest(raw), "p3_within_budget": fits, "format": "who_when",
                      "gold": {"agent": agent, "event_id": f"turn-{step}"}})
    manifest = {"schema_version": 1, "dataset_revision": REVISION, "experiment_id": SEED,
                "selection_counts": dict(counts), "profiles": ["P3", "P0"],
                "methods": ["constraints", {"name": "local_qwen", "method": "single_call",
                            "options": {"model": "qwen3:8b", "port": port, "timeout": 120}}],
                "comparisons": [{"left": [p, "local_qwen"], "right": [p, "constraints"]} for p in ("P3", "P0")],
                "record_timing": True, "bootstrap": {"seed": 2401, "samples": 2000}, "cases": cases}
    path = destination / "manifest.json"
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(path, len(cases), "held-out tasks", digest(path.read_bytes()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--port", type=int, default=11434)
    args = parser.parse_args()
    prepare(args.checkout, args.destination, args.port)

"""Prepare a fresh, grouped P0 evaluation using only a previously acquired Git checkout."""
import argparse
import hashlib
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

from prepare_heldout import EXPOSED, ROOT, REVISION
from forensics import evidence, model

SEED = "first-failure-holdout-v1"
QUOTAS = {"long": 8, "medium": 4, "short_within": 8}
PRIOR_LOCK = Path(__file__).with_name("heldout-lock.json")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def prepare(repo, dest, port):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(repo), *args])

    parent = {}
    def root(node):
        parent.setdefault(node, node)
        while node != parent[node]:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    rows = []
    prior = {row["source"] for row in json.loads(PRIOR_LOCK.read_text())["cases"]}
    for path in git("ls-tree", "-r", "--name-only", REVISION, "Who&When").decode().splitlines():
        if not path.endswith(".json"):
            continue
        _, family, name = path.split("/")
        if int(name[:-5]) in EXPOSED[family]:
            prior.add(path)
        raw = git("show", REVISION + ":" + path)
        data = json.loads(raw)
        question = " ".join(re.findall(r"\w+", data["question"].casefold()))
        qid = "id:" + str(data["question_ID"]).strip()
        a, b = sorted((root(qid), root("question:" + sha(question.encode()))))
        parent[b] = a
        rows.append((path, family, name, raw, data, qid))

    excluded = {root(qid) for path, _, _, _, _, qid in rows if path in prior}
    selection = []
    used = set()
    counts, strata = Counter(), Counter()
    for path, family, name, raw, data, qid in sorted(rows, key=lambda row: sha((SEED + row[0]).encode())):
        group = root(qid)
        if group in excluded:
            counts["exposed_group"] += 1
            continue
        norm = evidence.normalize(raw)
        try:
            at = int(data["mistake_step"])
        except (TypeError, ValueError):
            at = -1
        if not (0 <= at < len(norm["events"])) or norm["events"][at]["agent"] != data["mistake_agent"]:
            counts["unresolved_gold_pair"] += 1
            continue
        view = evidence.build_view(norm, "P0")
        payload, _ = model._citation_input(view)
        messages = [{"role":"system","content":model.PROMPT},
                    {"role":"user","content":model._encoded(payload).decode()}]
        fits = len(model._encoded(messages)) <= model.PROMPT_BYTES
        length = len(view["events"])
        stratum = "long" if length >= 20 else "medium" if length >= 13 else "short_within" if fits else "short_over"
        counts[stratum] += 1
        if group in used or strata[stratum] >= QUOTAS.get(stratum, 0):
            continue
        strata[stratum] += 1
        used.add(group)
        selection.append(({"id":family+"-"+name[:-5], "group":sha(group.encode()), "path":family+"-"+name,
            "source":path, "sha256":sha(raw), "format":"who_when", "turns":length, "stratum":stratum,
            "baseline_within_budget":fits, "gold":{"agent":data["mistake_agent"], "event_id":f"turn-{at}"}},raw))
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    options = {"model":"qwen3:8b","port":port,"timeout":120}
    manifest = {"schema_version":1, "dataset_revision":REVISION, "experiment_id":SEED,
                "selection_counts":dict(counts), "profiles":["P0"], "methods":["constraints",
                {"name":"current","method":"single_call","options":options},
                {"name":"revised","method":"first_failure","options":options}],
                "comparisons":[{"left":["P0","revised"],"right":["P0",m]} for m in ("current","constraints")],
                "record_timing":True, "bootstrap":{"seed":2401,"samples":2000},
                "cases":[c for c,_ in selection]}
    for c,raw in selection:
        (dest/c["path"]).write_bytes(raw)
    f = dest/"manifest.json"
    f.write_text(json.dumps(manifest,indent=2)+"\n")
    lock = {k:v for k,v in manifest.items() if k!="cases"}
    lock.update(manifest_sha256=sha(f.read_bytes()), prior_lock_sha256=sha(PRIOR_LOCK.read_bytes()),
                cases=[{k:v for k,v in c.items() if k!="gold"} for c,_ in selection])
    files = [Path(__file__), *[ROOT/"forensics"/(mod+".py") for mod in
                              ("first_failure","model","diagnosis","evidence","evaluation")]]
    lock["implementation_sha256"] = {p.name:sha(p.read_bytes()) for p in files}
    (dest/"lock.json").write_text(json.dumps(lock,indent=2)+"\n")
    print(len(selection), "distinct tasks",dict(strata), "manifest",lock["manifest_sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout",type=Path)
    parser.add_argument("destination",type=Path)
    parser.add_argument("--port",type=int,default=11434)
    args=parser.parse_args()
    prepare(args.checkout,args.destination,args.port)

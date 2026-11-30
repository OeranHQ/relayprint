# Who & When import audit

On 27 November 2026 the local adapter imported all **184 files and 4,092 history entries** in the authors’ pinned repository. All six logging profiles built successfully for each trace (1,104 views). The audit used Git object bytes in temporary storage with Python 3.9.6. It made zero model calls. These checks measure importer compatibility. Diagnostic accuracy requires a separate evaluation. [Pinned source tree](https://github.com/ag2ai/Agents_Failure_Attribution/tree/1bcbbd96ba563400cededae6189833b8ea59dcae/Who%26When)

Ten files spaced across the numbered filenames in each family received additional checks. All 20 passed, covering 472 turns and 774,408 raw bytes. Every checked source pointer, zero-based index and message text matched the original array entry. Each view's event IDs mapped back to valid original events. The table gives independent SHA-256 digests of the source bytes. Paths are relative to the upstream `Who&When/` directory.

| Source file | History entries | Bytes | SHA-256 |
| --- | ---: | ---: | --- |
| Hand-Crafted/1.json | 29 | 34160 | `d60c09368991cb7b978a26a4862664389bc937070bd6e0f6c3f7055ed6aac9e4` |
| Hand-Crafted/7.json | 25 | 39685 | `3ad2e731a8c8ed54629766a24b2449d7b830ca89c89caa3064000edb480b1984` |
| Hand-Crafted/14.json | 32 | 66472 | `00ed54755bc14caacfbe95ce268952fd64890defd77cf423c1c3bb64a589240d` |
| Hand-Crafted/20.json | 67 | 135888 | `94f2c1a061959280d67abdce4b9d7020a41a1faacee671059295ae0cc42bcb59` |
| Hand-Crafted/26.json | 33 | 32149 | `aad3b1ad33d7b668b80820676e164ca6b7bef2f0bf87061b342a529d1c9905ec` |
| Hand-Crafted/33.json | 9 | 16852 | `27519a4febb06c0fd7969da7ea4255f45edcac524d0627bafc1fb03ed085baf3` |
| Hand-Crafted/39.json | 49 | 61985 | `8c2dff2775197f38a7f03c7db49240ba89ae7acf61bc2f5c90544cadfed3981e` |
| Hand-Crafted/45.json | 21 | 26349 | `387f925ec0636a7f6cc34f00529eb583b060d32491af683302a27c328d76b9a1` |
| Hand-Crafted/52.json | 21 | 28017 | `d514e4a0f086a25f836e28145300da3cc6849d456cf40c9f04a1527b9ecc89a9` |
| Hand-Crafted/58.json | 106 | 153360 | `dc58c657acf137c365c9979fa64d3a3acfbde1140b6757591453a684aced2399` |
| Algorithm-Generated/1.json | 6 | 11626 | `9a3295bd60713bf8603ad91b2ef3e563cefca448195cf7a19a046fa0b6ba3408` |
| Algorithm-Generated/15.json | 10 | 19930 | `2ebcea095ae31c7926ecbe8b6cec44653b9a55da3181e055ea2667002719ba5d` |
| Algorithm-Generated/29.json | 10 | 25043 | `368ee1db49c0fbf1a9810d87c30544635afd5a6a923a633adfef9a3f1aa47053` |
| Algorithm-Generated/43.json | 9 | 14948 | `4cae5e3ef07176f3055d1ee962eca2bc739290f32b0518a4a379ce6ba304b441` |
| Algorithm-Generated/57.json | 5 | 20625 | `b4f86329a7c89da9fc3f8c0ed46a493692e01d72f1f9622575dec8457f3b0fbb` |
| Algorithm-Generated/70.json | 6 | 15519 | `f45034ff75b89b55c3d63d2bd09a173a7c2ca098853f58d45d5612d2ba5228fb` |
| Algorithm-Generated/84.json | 9 | 10164 | `fe7b56e4e241b51d6d4599b0562464f718cd6745974453de934fc58532755c0a` |
| Algorithm-Generated/98.json | 7 | 23482 | `9da310439b4cba8028b443443224b06961047599d427eb926f7f4fc1e295f66c` |
| Algorithm-Generated/112.json | 10 | 20762 | `48e2eb4577bf8e09f2d6618561bd5977d535fabfb9ef5c9deb89ad5f1a04c1d1` |
| Algorithm-Generated/126.json | 8 | 17392 | `0f498748c12decb5ecdc07ceedc37c3f54d989a4181c913bb6faf756f33d00c6` |

## Step numbering and label ambiguity

The upstream step-by-step judge enumerates the complete history starting at zero and prints that index as the predicted step. Its scorer reads the stored step as a string and compares it directly against the prediction. The local adapter's `turn-n` therefore addresses the upstream history index `n`. [Authors’ numbering code](https://github.com/ag2ai/Agents_Failure_Attribution/blob/1bcbbd96ba563400cededae6189833b8ea59dcae/Automated_FA/Lib/utils.py#L133-L171) · [Authors’ scorer](https://github.com/ag2ai/Agents_Failure_Attribution/blob/1bcbbd96ba563400cededae6189833b8ea59dcae/Automated_FA/evaluate.py#L45-L52)

All 20 sampled labels gave valid history indexes. In 18 cases the normalized speaker at that index exactly matched the stored actor label. In hand-crafted file 20 and generated file 15, neither the raw name/role nor the normalized actor matched. Moving back one turn did not resolve either case. Keep the original indexes and review those annotations before using them for a joint agent-and-step endpoint. The stored labels were inspected only by this audit after the views were built. [Upstream exact comparisons](https://github.com/ag2ai/Agents_Failure_Attribution/blob/1bcbbd96ba563400cededae6189833b8ea59dcae/Automated_FA/evaluate.py#L80-L91)

## Reproduce locally

From the project root, fetch the pinned public repository into a temporary folder. This acquisition is only needed to repeat the audit. The application starts offline. The upstream repository includes an MIT license. Review upstream and embedded task terms when acquiring or redistributing data. [Repository license](https://github.com/ag2ai/Agents_Failure_Attribution/blob/1bcbbd96ba563400cededae6189833b8ea59dcae/LICENSE)

```sh
export AUDIT_REPO="$(mktemp -d)"
git -C "$AUDIT_REPO" init --quiet
git -C "$AUDIT_REPO" fetch --depth=1 https://github.com/ag2ai/Agents_Failure_Attribution.git 1bcbbd96ba563400cededae6189833b8ea59dcae
python3 - <<'PY'
import hashlib
import json
import os
import subprocess
from forensics.evidence import PROFILES, build_view, normalize, source_map

revision = "1bcbbd96ba563400cededae6189833b8ea59dcae"
sample = {
    "Hand-Crafted": {1, 7, 14, 20, 26, 33, 39, 45, 52, 58},
    "Algorithm-Generated": {1, 15, 29, 43, 57, 70, 84, 98, 112, 126},
}

def git(*args):
    return subprocess.check_output(["git", "-C", os.environ["AUDIT_REPO"], *args])

paths = git("ls-tree", "-r", "--name-only", revision, "Who&When").decode().splitlines()
total = turns = sampled = sample_turns = actor_matches = 0
for path in sorted(p for p in paths if p.endswith(".json")):
    raw = git("show", revision + ":" + path)
    norm = normalize(raw)
    views = [build_view(norm, profile) for profile in PROFILES]
    total += 1
    turns += len(norm["events"])
    _, family, filename = path.split("/")
    if int(filename.removesuffix(".json")) not in sample[family]:
        continue
    source = json.loads(raw)
    history = source["history"]
    checksum = hashlib.sha256(raw).hexdigest()
    assert norm["source_hash"] == checksum
    assert len(history) == len(norm["events"])
    for i, (original, event) in enumerate(zip(history, norm["events"])):
        assert (event["id"], event["source_index"], event["source_ref"]) == (f"turn-{i}", i, f"#/history/{i}")
        assert event["data"].get("text") == original.get("content")
    for view in views:
        mapping = source_map(norm, view["profile"])
        assert {e["id"] for e in view["events"]} == set(mapping)
        assert all(v in {e["id"] for e in norm["events"]} for v in mapping.values())
    idx = int(source["mistake_step"])
    assert 0 <= idx < len(history)
    actor_matches += norm["events"][idx]["agent"] == source["mistake_agent"]
    sampled += 1
    sample_turns += len(history)
    print(family, filename, len(history), len(raw), checksum)
print("Files, turns, sampled files, sampled turns, sample actor matches:",
      total, turns, sampled, sample_turns, actor_matches)
PY
```

The final count line should read `184 4092 20 472 18`. Compare the printed per-file digests with the table. The project stores the audit measurements and the original synthetic fixtures.

"""Post-hoc byte comparison. Replay both cohorts before using this supplement."""

import hashlib
import json
import sys
import tarfile
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.e44b.plan import PARAM
from tools.e44b.source import extract

# isort: split
from audit import NS, require
from grader import extract as legacy


def cells(root):
    hashes = json.loads((root / "agent.sha256.json").read_bytes())
    with tarfile.open(root / "agent.tar.gz") as archive:
        for member in archive:
            if member.name.startswith("agent/cells/"):
                data = archive.extractfile(member).read()
                require(
                    hashlib.sha256(data).hexdigest() == hashes.pop(member.name),
                    "changed cell",
                )
                yield Path(member.name).stem, json.loads(data)
    require(not any(k.startswith("agent/cells/") for k in hashes), "missing cells")


def text(attempt):
    return attempt["reply"]["choices"][0]["message"]["content"] or ""


def audit(results):
    old = dict(cells(results / "e44/evidence"))
    new = results / "e44b/evidence"
    rows = []
    for seed in PARAM["seeds"]:
        before = old[f"{seed}-backlog-blood"]
        after = dict(cells(new / f"{seed}-qwen4"))[f"{seed}-qwen4-backlog-blood"]
        first = before["attempts"][0]
        live = after["attempts"][0]
        submitted = live["judge"]["source"]
        require(
            first["request"] == live["request"] and text(first) == text(live),
            "different first request or reply",
        )
        require(
            before["attempts"][-1]["judge"]["verdict"]
            == live["judge"]["verdict"]
            == "pass",
            "live pass missing",
        )
        require(
            submitted == extract(text(first)) == legacy(text(before["attempts"][-1])),
            "different submitted function",
        )
        rows.append(
            (
                seed,
                len(submitted.encode()),
                legacy(text(first)) != submitted,
                len(before["attempts"]),
                len(after["attempts"]),
                (before["end"] - before["start"]) / NS,
                (live["received"] - after["start"]) / NS,
                (after["end"] - after["start"]) / NS,
            )
        )
    print("# Did the original Blood signature reach the judge?\n")
    print(
        "Post-hoc audit of the Qwen4 bounded backlog. All three first requests and first reply texts matched across nights. Each newly submitted function matched the bytes eventually accepted in the pilot. Times are seconds from the first request.\n"
    )
    print(
        "| Seed | Bytes | Pilot dropped line | Pilot attempts | New attempts | Pilot verdict | New receipt | New verdict |"
    )
    print("|---|---:|---|---:|---:|---:|---:|---:|")
    for seed, size, lost, n1, n2, v1, r2, v2 in rows:
        print(
            f"| {seed} | {size} | {'yes' if lost else 'no'} | {n1} | {n2} | {v1:.3f} | {r2:.3f} | {v2:.3f} |"
        )
    old_end, received, end = (median(r[i] for r in rows) for i in (5, 6, 7))
    print(
        f"\nMedian time to acceptance was {old_end:.3f} s in the pilot. In the new run the median receipt time was {received:.3f} s and the median acceptance time was {end:.3f} s. The two lost signatures explain the extra retries. Machine load and generation times also changed, so the timing difference alone cannot isolate the parser's effect."
    )
    attempts = []
    for seed in PARAM["seeds"]:
        group = [
            cell
            for name, cell in cells(new / f"{seed}-inkling")
            if name.startswith(f"{seed}-inkling-retry-")
        ]
        require(len(group) == 5, "incomplete Inkling scheduler set")
        attempts.extend(a for cell in group for a in cell["attempts"])
    capped = [
        a
        for a in attempts
        if a["judge"]["verdict"] == "length"
        and not text(a)
        and a["reply"]["usage"]["completion_tokens"] == a["request"]["max_tokens"]
    ]
    print(
        f"\n## Inkling 2 Mini on the retry scheduler\n\n{len(capped)} of {len(attempts)} attempts hit the generation limit with empty final text. Those attempts supplied no function to the compiler. This describes the tested token budget and template."
    )


if __name__ == "__main__":
    audit(ROOT / "results")

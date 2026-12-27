"""Post-hoc fence sensitivity, with no new model calls and no changes to v1."""

import argparse
import hashlib
import importlib.util
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/e44"))
from audit import NS, load, require
from grader import extract, image_id, sandbox
from meter import write
from protocol import check_hold
from tasks import oracle, suite

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("e44_verify", HERE / "verify-44-blood.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


def preserve(text):
    """Treat only a single short language tag or a blank line as fence metadata."""
    source = extract(text)
    if source is None or text.count("```") != 2:
        return source
    body = text.split("```")[1]
    first, sep, _ = body.partition("\n")
    if not sep or re.fullmatch(r"[a-zA-Z0-9_+#.\-]*", first.strip()):
        return source
    return body.strip()


CONTROLS = {
    "union": """priv fn solve(xs: Vec<u64>) -> u64 {
    let ticks: Vec<u64> = Vec.filled(200, 0)
    let i: u64 = 0
    while i < xs.len() {
        for t in xs[i]..xs[i + 1] {
            ticks[t] = 1
        }
        i += 2
    }
    let count: u64 = 0
    for v in ticks {
        count += v
    }
    count
}""",
    "retry": """priv fn solve(xs: Vec<u64>) -> u64 {
    let n = xs.len() / 2
    let ready: Vec<u64> = []
    let remaining: Vec<u64> = []
    let delay: Vec<u64> = Vec.filled(n, 1)
    for i in 0..n {
        ready.push(xs[i * 2])
        remaining.push(xs[i * 2 + 1])
    }
    let score: u64 = 0
    let clock: u64 = 0
    let done: u64 = 0
    while done < n {
        let best: u64 = 0
        for i in 0..n {
            if ready[i] < ready[best] {
                best = i
            }
        }
        clock = std.num.max(clock, ready[best]) + 1
        if remaining[best] > 0 {
            remaining[best] -= 1
            ready[best] = clock + delay[best]
            delay[best] *= 2
        } else {
            ready[best] = std.u64.MAX
            done += 1
            score += clock * (best + 1)
        }
    }
    score
}""",
}


def changed(root):
    for path in sorted((root / "cells").glob("*.json")):
        d = load(path)
        for i, a in enumerate(d["attempts"], 1):
            if "reply" not in a:
                continue
            raw = a["reply"]["choices"][0]["message"]["content"]
            source = preserve(raw)
            if source != extract(raw):
                yield (
                    f"{path.stem}-{i}",
                    d["labels"]["task"],
                    d["labels"]["language"],
                    source,
                    a["judge"]["verdict"],
                    (a["received"] - d["start"]) / NS,
                )
    for task, source in CONTROLS.items():
        yield "control-" + task, task, "blood", source, "control", None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("agent", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--replay", action="store_true")
    args = p.parse_args()
    image = load(args.agent / "server.json")["image"]
    if not args.replay:
        check_hold()
        require(image == image_id(), "different image")
        args.out.mkdir()
    records = []
    for name, task, lang, source, original, received in changed(args.agent):
        path = args.out / (name + ".json")
        sha = hashlib.sha256(source.encode()).hexdigest()
        cases = suite(task) + verify.challenge(task)
        if args.replay:
            doc = load(path)
            require(doc["sha256"] == sha and doc["image"] == image, "source drift")
            result = doc["result"]
        else:
            result = sandbox(image, lang, source, cases)
            write(path, {"sha256": sha, "image": image, "result": result})
        expected = [str(oracle(task, x)) for x in cases[:200]] + [
            str(verify.alternate(task, x)) for x in cases[200:]
        ]
        ok = (
            result["stage"] == "output"
            and result["status"] == 0
            and result["output"].splitlines() == expected
        )
        if original == "control":
            require(ok, "control failed: " + str(result)[:500])
        after = "pass" if ok else result["stage"]
        records.append((name, original, after, received))
        print(name, original, after, round(received, 3) if received else "control")
    require(
        len(records) == len(list(args.out.glob("*.json"))), "unexpected audit files"
    )
    matches = [r for r in records if r[1] != "control"]
    print(
        len(matches),
        "changed extractions,",
        sum(r[2] == "pass" for r in matches),
        "passing on replay. Seconds end at original receipt, before compilation.",
    )


if __name__ == "__main__":
    main()

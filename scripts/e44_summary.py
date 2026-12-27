"""Descriptive audit of the recorded repair paths. Never substitute counterfactual times."""

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/e44"))
from audit import NS, load, require
from e44_parser import changed, verify
from runtime import LANGS
from tasks import TASKS, oracle, suite


def inspect(root, checks):
    restored = {}
    for name, task, _lang, _source, original, _received in changed(root):
        if original == "control":
            continue
        result = load(checks / (name + ".json"))["result"]
        expected = [str(oracle(task, x)) for x in suite(task)] + [
            str(verify.alternate(task, x)) for x in verify.challenge(task)
        ]
        restored[name] = (
            result["stage"] == "output" and result["output"].splitlines() == expected
        )
    for path in sorted((root / "cells").glob("*.json")):
        d = load(path)
        lang, task = d["labels"]["language"], d["labels"]["task"]
        first = None
        for i, attempt in enumerate(d["attempts"], 1):
            ident = f"{path.stem}-{i}"
            judge = attempt["judge"]
            verdict = judge["verdict"]
            recovered = restored.get(ident, False)
            passed = verdict == "pass"
            if first is None and (passed or recovered):
                first = i
            yield {
                "id": path.stem,
                "task": task,
                "lang": lang,
                "attempt": i,
                "v1": verdict,
                "fence_checked": ident in restored,
                "fence_recovered": recovered,
                "earliest_passing_text": first == i,
                "received_s": (attempt["received"] - d["start"]) / NS,
                "verdict_s": (attempt["end"] - d["start"]) / NS,
                "request_s": (attempt["received"] - attempt["issued"]) / NS,
                "sandbox_s": judge["sandbox_ns"] / NS,
                "status": judge.get("status"),
                "input_tokens": attempt["reply"]["usage"]["prompt_tokens"],
                "output_tokens": attempt["reply"]["usage"]["completion_tokens"],
            }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("parser", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    rows = list(inspect(args.data / "agent", args.parser))
    require(len({r["id"] for r in rows}) == 45, "incomplete agent trial set")
    args.out.mkdir()
    with (args.out / "attempts.csv").open("x", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    def table(group):
        passes = [r for r in group if r["v1"] == "pass"]
        first = [r for r in group if r["earliest_passing_text"]]
        last = {r["id"]: r for r in group}
        require(
            {r["id"] for r in passes} == {r["id"] for r in first},
            "parser changed solved set",
        )
        return {
            "trials": len(last),
            "attempts": len(group),
            "v1_first_pass": sum(r["attempt"] == 1 for r in passes),
            "solved": len(passes),
            "first_response_passes_with_fence_fix": sum(
                r["attempt"] == 1 for r in first
            ),
            "median_text_s": median(r["received_s"] for r in first) if first else None,
            "median_verdict_s": median(r["verdict_s"] for r in passes)
            if passes
            else None,
            "all_spent_s": sum(r["verdict_s"] for r in last.values()),
            "input_tokens": sum(r["input_tokens"] for r in group),
            "output_tokens": sum(r["output_tokens"] for r in group),
            "outcomes": dict(Counter(r["v1"] for r in group)),
            "timeouts": sum(r["status"] == "timeout" for r in group),
            "affected": sum(r["fence_checked"] for r in group),
            "recovered": sum(r["fence_recovered"] for r in group),
        }

    report = {
        "overall": table(rows),
        "languages": {k: table([r for r in rows if r["lang"] == k]) for k in LANGS},
        "by_task": {
            task: {
                k: table([r for r in rows if r["lang"] == k and r["task"] == task])
                for k in LANGS
            }
            for task in TASKS
        },
    }
    with (args.out / "breakdown.json").open("x") as f:
        json.dump(report, f, indent=2, sort_keys=True)
        f.write("\n")
    print(report["overall"])
    print("task language solved first_reply_s_among_passing v1_verdict_s_among_passing")
    for task in TASKS:
        for lang, d in report["by_task"][task].items():
            print(task, lang, d["solved"], d["median_text_s"], d["median_verdict_s"])
    for stage in ("runtime", "agent"):
        samples = (args.data / stage / "samples.jsonl").read_text().splitlines()
        a, b = json.loads(samples[0]), json.loads(samples[-1])
        print(
            stage,
            len(samples),
            a["timestamp"],
            b["timestamp"],
            (b["t"] - a["t"]) / NS,
            "s",
            median(json.loads(line)["gpu_active_ratio"] for line in samples),
            "median GPU active fraction",
        )


if __name__ == "__main__":
    main()

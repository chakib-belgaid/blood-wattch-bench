"""Replay all nine local blocks. Only --challenge executes code, inside the fixed judge."""

import argparse
import hashlib
import importlib.util
import json
import tempfile
from datetime import datetime
from pathlib import Path

from audit import NS, Trace, load, require
from grader import image_id, sandbox
from meter import write
from tasks import TASKS

from . import ROOT, trial
from .deployment import SPEC, identity, validate_warm
from .plan import RECEIPT, frozen, groups, idle, schedule
from .report import render

SCRIPTS = ROOT / "scripts"


def pilot_module(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pilot = pilot_module("analyze-44-blood")
challenge = pilot_module("verify-44-blood")
archive = pilot_module("e44_evidence")


def attempts(cell, name):
    previous = cell["start"]
    for i, a in enumerate(cell["attempts"], 1):
        judge = a["judge"]
        text = judge.get("source")
        reply = a.get("reply", {})
        usage = reply.get("usage", {})
        yield {
            "id": name,
            "attempt": i,
            "verdict": judge["verdict"],
            "received_s": (a["received"] - cell["start"]) / NS if reply else None,
            "end_s": (a["end"] - cell["start"]) / NS,
            "attempt_s": (a["end"] - previous) / NS,
            "request_s": (a["received"] - a["issued"]) / NS,
            "sandbox_s": judge.get("sandbox_ns", 0) / NS,
            "source_sha256": hashlib.sha256(text.encode()).hexdigest()
            if text
            else None,
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
        }
        previous = a["end"]


def validate_block(root, seed, key, receipt):
    require(load(root / "method.json") == receipt, "different method")
    require(
        load(root / "host.json") == load(RECEIPT.with_name("host.json")),
        "different host",
    )
    require(
        load(root / "meter.json") == load(RECEIPT.with_name("meter.json")),
        "different meter",
    )
    require(load(root / "server.json") == identity(key), "different deployment")
    validate_warm(key, load(root / "warm.json"))
    start = load(root / "start.json")
    require(
        start["seed"] == seed
        and start["model"] == key
        and datetime.fromisoformat(start["time"]) >= SPEC["not_before"],
        "launch identity or time",
    )
    cases = schedule(seed)
    require(
        load(root / "schedule.json") == [list(s) for s in cases], "changed schedule"
    )
    names = {f"{s}-{key}-{t}-{l}" for s, t, l in cases}
    require(
        {p.name for p in (root / "cells").iterdir()} == {n + ".json" for n in names}
        and {p.name for p in (root / "runs").iterdir()} == names,
        "wrong trial set",
    )
    return cases


def check_source(path, source, lang, cases, expected, execute):
    sha = hashlib.sha256(source.encode()).hexdigest()
    if execute and not path.exists():
        result = sandbox(SPEC["image"], lang, source, cases)
        write(path, {"sha256": sha, "image": SPEC["image"], "result": result})
    doc = load(path)
    require(
        doc["sha256"] == sha and doc["image"] == SPEC["image"],
        "challenge input mismatch",
    )
    result = doc["result"]
    return (
        result["stage"] == "output"
        and result["status"] == 0
        and result["output"].splitlines() == expected
    )


def analyze(data, out, execute=False):
    receipt = frozen()
    if execute:
        idle()
        require(image_id() == SPEC["image"], "challenge judge drift")
    require(
        {p.name for p in data.iterdir()} == {f"{s}-{k}" for s, k in groups()},
        "wrong blocks",
    )
    tests = {t: challenge.challenge(t) for t in TASKS}
    expected = {
        t: [str(challenge.alternate(t, x)) for x in cases] for t, cases in tests.items()
    }
    rows, details = [], []
    seen = set()
    last = 0
    for seed, key in groups():
        directory = data / f"{seed}-{key}"
        root = directory / "agent"
        cases = validate_block(root, seed, key, receipt)
        trace = Trace(root)
        checks = directory / "verification"
        if execute:
            checks.mkdir(exist_ok=True)
        verified = set()
        for _, task, lang in cases:
            name = f"{seed}-{key}-{task}-{lang}"
            cell = load(root / "cells" / (name + ".json"))
            require(last < cell["start"], "trial order or overlapping clocks")
            last = cell["end"]
            row = trial.replay(cell, key, seed, task, lang)
            terminal = load(root / "runs" / name / "mcp-capture-terminal.json")
            require(terminal["capture_id"] not in seen, "reused capture")
            seen.add(terminal["capture_id"])
            ids = trace.verify(name, cell["labels"])
            row.update(pilot.window(trace, ids, cell["start"], last, False))
            confirmed = False
            if row["passed"]:
                source = cell["attempts"][-1]["judge"]["source"]
                confirmed = check_source(
                    checks / (name + ".json"),
                    source,
                    lang,
                    tests[task],
                    expected[task],
                    execute,
                )
                verified.add(name + ".json")
            rows.append(
                {
                    "id": name,
                    "seed": seed,
                    "model": key,
                    "task": task,
                    "lang": lang,
                    "capture": terminal["capture_id"],
                    "confirmed": confirmed,
                    **row,
                }
            )
            details.extend(attempts(cell, name))
        require({p.name for p in checks.iterdir()} == verified, "challenge coverage")
        print(
            seed,
            key,
            "verified",
            len(cases),
            "trials,",
            len(verified),
            "accepted submissions checked",
            flush=True,
        )
    return render(rows, details, out, receipt["sha256"])


def transfer(source, dest, pack):
    dest.mkdir()
    require(
        {p.name for p in source.iterdir()} == {f"{s}-{k}" for s, k in groups()},
        "wrong blocks",
    )
    for seed, key in groups():
        group = f"{seed}-{key}"
        if not pack:
            require(
                {p.name for p in (source / group).iterdir()}
                == {
                    k + ext
                    for k in ("agent", "verification")
                    for ext in (".tar.gz", ".sha256.json")
                },
                "extra or missing archive",
            )
        for stage in ("agent", "verification"):
            (archive.pack if pack else archive.unpack)(
                source / group, dest / group, stage
            )
            if not pack and stage == "verification":
                # E44 stores no members for a block with no passing answers.
                (dest / group / stage).mkdir(exist_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--challenge",
        action="store_true",
        help="run independent cases in Docker after capture",
    )
    parser.add_argument(
        "--pack", type=Path, help="write new evidence from a checked acquisition"
    )
    parser.add_argument(
        "--archive", action="store_true", help="replay only from stored archives"
    )
    args = parser.parse_args()
    require(
        not args.archive or (not args.challenge and not args.pack),
        "archive replay is read only",
    )
    with tempfile.TemporaryDirectory() as tmp:
        data = args.data
        if args.archive:
            data = Path(tmp) / "data"
            transfer(args.data, data, False)
        doc = analyze(data, args.out, args.challenge)
        if args.pack:
            transfer(data, args.pack, True)
        print(json.dumps(doc, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

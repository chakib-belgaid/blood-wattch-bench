"""Reproduce the six-language tables from private evidence. No inference during replay."""

import argparse
import gzip
import hashlib
import json
import shutil
import subprocess as sp
import sys
import tempfile
import tomllib
from datetime import datetime
from pathlib import Path

from audit import Trace, load, require
from meter import digest, write

from tools.e44b.replay import archive, attempts

from . import LAB, PREFLIGHT, ROOT, judge, plan, report, trial, worker_audit
from . import deployment as llm
from .workload import groups, order


def validate_block(root, seed, key, receipt):
    require(
        load(root / "method.json") == {"sha256": receipt["sha256"]}, "method changed"
    )
    for name in ("host", "meter"):
        expected = PREFLIGHT / ("client.json" if name == "host" else "meter.json")
        require(load(root / (name + ".json")) == load(expected), f"{name} changed")
    require(
        load(root / "server.json") == plan.server(key, receipt["target"]),
        "deployment changed",
    )
    llm.validate_warm(key, load(root / "warm.json"))
    start = load(root / "start.json")
    stamp = datetime.fromisoformat(start["time"])
    plan.night(stamp)
    require(
        start["seed"] == seed and start["model"] == key and stamp.tzinfo is not None,
        "block start",
    )
    cases = list(order(seed, agent=True))
    require(
        load(root / "schedule.json") == [list(s) for s in cases], "schedule changed"
    )
    names = {f"{seed}-{key}-{t}-{l}" for t, l in cases}
    require(
        {p.name for p in (root / "cells").iterdir()} == {n + ".json" for n in names}
        and {p.name for p in (root / "runs").iterdir()} == names
        and not (root / "infrastructure-failure.json").exists(),
        "unexpected trial set or infrastructure fault",
    )
    return cases, stamp


def agents(data, receipt, execute):
    require(
        {p.name for p in data.iterdir()} == {f"{s}-{k}" for s, k in groups()},
        "wrong blocks",
    )
    target = receipt["target"]
    if execute:
        plan.active()
        plan.prior.idle()
        judge.invoke(target, {"probe": True})
    rows, details = [], []
    seen = set()
    last = 0
    prev_stamp = None
    for seed, key in groups():
        directory = data / f"{seed}-{key}"
        root = directory / "agent"
        cases, stamp = validate_block(root, seed, key, receipt)
        require(prev_stamp is None or stamp > prev_stamp, "blocks out of order")
        prev_stamp = stamp
        trace = Trace(root)
        checks = directory / "verification"
        if execute:
            checks.mkdir(exist_ok=True)
        verified = set()
        for task, lang in cases:
            name = f"{seed}-{key}-{task}-{lang}"
            cell = load(root / "cells" / (name + ".json"))
            require(last < cell["start"], "trial order or overlapping clocks")
            last = cell["end"]
            row = trial.replay(cell, target, key, seed, task, lang)
            capture = load(root / "runs" / name / "mcp-capture-terminal.json")[
                "capture_id"
            ]
            require(capture and capture not in seen, "missing or reused capture")
            seen.add(capture)
            ids = trace.verify(name, cell["labels"])
            # Only inspect the time boundary here. Do not estimate energy.
            require(
                trace.times[ids[0] - 1] < last
                and trace.times[ids[-1] - 1] > cell["start"],
                "disjoint MCP capture",
            )
            confirmed = False
            if row["passed"]:
                source = cell["attempts"][-1]["judge"]["source"]
                confirmed = trial.independent(
                    target,
                    source,
                    lang,
                    task,
                    checks / (name + ".json"),
                    execute=execute,
                )
                verified.add(name + ".json")
            rows.append(
                {
                    "id": name,
                    "seed": seed,
                    "model": key,
                    "task": task,
                    "lang": lang,
                    "capture": capture,
                    "confirmed": confirmed,
                    "verdict_wait_s": row["pass_s"] - row["response_s"]
                    if row["passed"]
                    else None,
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
            "captures and",
            len(verified),
            "challenge results",
            flush=True,
        )
    return rows, details


def check_lab(index, summary, spec, target):
    require(
        index["experiment"] == LAB.name
        and index["spec"] == spec
        and index["params"] == spec["params"],
        "worker plan changed",
    )
    require(
        index["system"]["boot_id"] == target["boot_id"]
        and index["system"]["kernel"] == target["kernel"],
        "testbed rebooted or changed",
    )
    require(
        len(index["repeats"]) == 1
        and index["repeats"][0]["returncode"] == 0
        and index.get("finished")
        and not index.get("aborted"),
        "invalid repeat",
    )
    require(
        summary
        == {
            "manifest_sha256": target["target"],
            "trials": spec["params"]["trials"],
            "mismatches": [],
        },
        "worker summary rejected",
    )


def capture_index(folder, source):
    plan.active()
    result = sp.check_output(
        [sys.executable, "-B", ROOT / "scripts/check-run.py", folder], text=True
    )
    index = load(folder / "index.json")
    require(
        index["run_id"] == folder.name
        and result.startswith("VALID  " + folder.name + "\n"),
        "wrong lab run",
    )
    directory = folder / "r001"
    summary = load(directory / "summary.json")
    spec = tomllib.loads((LAB / "experiment.toml").read_text())
    check_lab(index, summary, spec, load(PREFLIGHT / "target.json"))
    raw = directory / "workers.json"
    with raw.open("rb") as f, gzip.GzipFile(filename=source, mode="xb", mtime=0) as g:
        shutil.copyfileobj(f, g)
    # Keep the original runner directory locally. Only timing and identifying
    # metadata from the standard lab wrapper enter this study's replay bundle.
    fields = (
        "run_id",
        "experiment",
        "experiment_hash",
        "started",
        "finished",
        "spec",
        "params",
    )
    info = {k: index[k] for k in fields}
    info["system"] = {k: index["system"][k] for k in ("boot_id", "kernel", "cpu_model")}
    info["repeats"] = [
        {
            k: index["repeats"][0][k]
            for k in ("repeat", "returncode", "wall_s", "temp_c_end")
        }
    ]
    write(
        PREFLIGHT / "worker-run.json",
        {
            "index": info,
            "summary": summary,
            "index_sha256": digest(folder / "index.json"),
            "worker_sha256": digest(raw),
            "validation": result,
        },
    )


def workers(source, receipt, out, *, first=False):
    record = load(PREFLIGHT / "worker-run.json")
    check_lab(
        record["index"],
        record["summary"],
        tomllib.loads((LAB / "experiment.toml").read_text()),
        load(PREFLIGHT / "target.json"),
    )
    with gzip.open(source, "rb") as f:
        raw = f.read()
    require(
        hashlib.sha256(raw).hexdigest() == record["worker_sha256"],
        "different raw output",
    )
    data = json.loads(raw)
    meta = load(PREFLIGHT / "workers.json")["build"]
    rows = worker_audit.review(data, meta, {"broker": 0, "worker": 2})
    checked = {
        "run_id": record["index"]["run_id"],
        "record_sha256": digest(PREFLIGHT / "worker-run.json"),
        "method": receipt["sha256"],
        "trials": len(rows),
        "sha256": digest(source),
        "jobs": sum(len(c["rows"]) for c in data["cells"]),
    }
    path = PREFLIGHT / "workers-validated.json"
    if first:
        plan.active()
        write(path, checked)
    require(load(path) == checked, "different worker evidence")
    worker_audit.tables(rows, out)
    print("verified", checked, flush=True)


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
    parser.add_argument("workers", type=Path, help="gzip of raw workers.json")
    parser.add_argument("out", type=Path, help="new directory for tables")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--accept-workers",
        type=Path,
        help="check the original lab directory, archive raw results and admit controller",
    )
    group.add_argument(
        "--challenge", type=Path, help="retest live captures in the sealed Linux judge"
    )
    group.add_argument("--archive", type=Path, help="verify saved agent data offline")
    parser.add_argument(
        "--pack", type=Path, help="save checked captures in this new directory"
    )
    args = parser.parse_args()
    require(not args.pack or args.challenge, "only pack checked live captures")
    receipt = plan.frozen()
    args.out.mkdir()
    if args.accept_workers:
        capture_index(args.accept_workers, args.workers)
    workers(args.workers, receipt, args.out, first=bool(args.accept_workers))
    if args.accept_workers:
        return
    with tempfile.TemporaryDirectory() as tmp:
        if args.archive:
            source = Path(tmp) / "data"
            transfer(args.archive, source, False)
        else:
            source = args.challenge
        rows, details = agents(source, receipt, bool(args.challenge))
        result = report.render(rows, details, args.out, receipt["sha256"])
        print(result["scope"], result["confirmed"], "/", result["trials"], flush=True)
        if args.pack:
            args.pack.mkdir()
            transfer(source, args.pack / "agents", True)
            shutil.copyfile(args.workers, args.pack / "workers.json.gz")


if __name__ == "__main__":
    main()

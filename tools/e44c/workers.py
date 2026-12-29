"""Build, check and time trusted hand-written workers. No model code here."""

import argparse
import itertools
import json
import os
import platform
import subprocess as sp
import sys
import time
from pathlib import Path

import runtime
from audit import load, require
from meter import digest, write

from . import HERE, ROOT
from .compile_rattle import build_command
from .workload import LANGUAGES, hashed, worker_plan

BIN = ROOT / "artifacts" / "bin"
VERSION = "workers.json"
INPUTS = {
    "node": Path("/usr/bin/node"),
    "python": Path(sys.executable),
    "javascript": runtime.SRC / "worker.mjs",
    "python_script": runtime.SRC / "worker.py",
}


def build(with_rattle=True):
    require(not BIN.exists(), "use a fresh directory")
    BIN.parent.mkdir(exist_ok=True)
    runtime.build(BIN)
    meta = load(BIN / "build.json")
    if with_rattle:
        cmd = build_command("worker.rt", BIN / "rattle", worker=True)
        sp.run(cmd, check=True, timeout=600, cwd=HERE)
        meta["commands"]["rattle"] = [
            s if s != str(BIN / "rattle") else "rattle" for s in cmd
        ]
        meta["sha256"]["rattle"] = digest(BIN / "rattle")
        meta["rattle_compiler"] = digest(Path("/opt/rattle/rattle"))
        meta["rattle_proofs"] = False
    meta["inputs"] = {k: digest(path) for k, path in INPUTS.items()}
    write(BIN / VERSION, meta)
    return meta


def verify(meta, with_rattle=True):
    native = {"blood", "rust", "cpp", "oracle"}
    if with_rattle:
        native.add("rattle")
        require(
            meta.get("rattle_proofs") is False
            and meta["rattle_compiler"] == digest(Path("/opt/rattle/rattle")),
            "compiler changed",
        )
    require(meta["sha256"] == {k: digest(BIN / k) for k in native}, "changed worker")
    require(
        meta["inputs"] == {k: digest(path) for k, path in INPUTS.items()},
        "changed interpreter or script",
    )


def smoke(with_rattle=True):
    """Include overflow and empty jobs. Use 32 outstanding before any measurement."""
    meta = load(BIN / VERSION)
    verify(meta, with_rattle)
    tasks = [
        (i, kind, seed, n)
        for i, (kind, seed, n) in enumerate(
            itertools.product(
                ("backlog", "bins"),
                (0, 1, 1 << 31, (1 << 32) - 1, 4401),
                (0, 1, 2, 255, 65536),
            )
        )
    ]
    expected = runtime.prepare(BIN, tasks)
    tests = []
    for lang in LANGUAGES:
        if lang == "rattle" and not with_rattle:
            continue
        with runtime.worker(BIN, lang) as proc:
            for depth in (1, 32):
                _, rows = runtime.dispatch(proc, tasks, depth)
                require(
                    runtime.answers(rows) == expected,
                    f"{lang} depth {depth}: reference mismatch",
                )
                tests.append([lang, depth, len(rows), hashed(expected)])
    return {"build": meta, "smoke": tests}


def collect(broker_cpu, worker_cpu):
    require(
        (platform.system(), platform.machine()) == ("Linux", "x86_64"),
        "Linux amd64 only",
    )
    meta = load(BIN / VERSION)
    verify(meta)
    require(
        broker_cpu != worker_cpu
        and {worker_cpu, broker_cpu} <= os.sched_getaffinity(0),
        "need separate CPUs",
    )
    os.sched_setaffinity(0, {broker_cpu})
    warm, expected_warm = runtime.warmup(BIN)
    refs = {}
    plan = worker_plan()
    for seed, case, _ in plan:
        key = f"{seed}-{case}"
        if key not in refs:
            refs[key] = runtime.prepare(BIN, runtime.jobs(case, seed))
    cells = []
    for seed, case, lang in plan:
        jobs = runtime.jobs(case, seed)
        depth = 32 if case == "queue32" else 1
        # All runtime helper threads inherit the worker's CPU at process creation.
        os.sched_setaffinity(0, {worker_cpu})
        with runtime.worker(BIN, lang) as proc:
            os.sched_setaffinity(0, {broker_cpu})
            require(os.sched_getaffinity(proc.pid) == {worker_cpu}, "worker migrated")
            require(
                runtime.answers(runtime.dispatch(proc, warm, 1)[1]) == expected_warm,
                f"{lang} warm-up failed",
            )
            time.sleep(1.25)
            start, rows = runtime.dispatch(proc, jobs, depth)
        key = f"{seed}-{case}"
        cells.append(
            {
                "id": f"{key}-{lang}",
                "input_sha256": hashed(jobs),
                "start": start,
                "rows": rows,
                "correct": runtime.answers(rows) == refs[key],
            }
        )
    return {
        "build": meta,
        "cpu": {"worker": worker_cpu, "broker": broker_cpu},
        "reference": refs,
        "cells": cells,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=("build", "check", "smoke-five", "capture"))
    parser.add_argument("--broker", type=int, default=0)
    parser.add_argument("--worker", type=int, default=2)
    args = parser.parse_args()
    require(os.getuid() != 0, "run workers unprivileged")
    if args.step == "capture":
        result = collect(args.broker, args.worker)
    else:
        if args.step != "check":
            # Blood writes build diagnostics to stdout. Only emit JSON on fd 1.
            with os.fdopen(os.dup(1), "w") as saved:
                try:
                    os.dup2(2, 1)
                    build(args.step != "smoke-five")
                finally:
                    os.dup2(saved.fileno(), 1)
        result = smoke(args.step != "smoke-five")
    print(json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False))


if __name__ == "__main__":
    main()

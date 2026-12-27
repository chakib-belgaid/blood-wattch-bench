"""Warm fixed-work jobs. One worker and one broker per cell, no model resident."""

import argparse
import collections
import os
import platform
import random
import selectors
import subprocess as sp
import sys
import tempfile
import time
import tomllib
from contextlib import contextmanager, nullcontext
from pathlib import Path

from audit import require
from meter import NS, digest, meter, now, write
from protocol import check_hold, fingerprint

HERE = Path(__file__).resolve().parent
SRC = HERE / "workers"
PARAM = tomllib.loads((HERE / "experiment.toml").read_text())["params"]
LANGS = PARAM["languages"]
CASES = ("backlog", "bins", "queue1", "queue32", "long-backlog", "long-bins")


def build(out):
    out = out.resolve()
    out.mkdir()
    flags = {
        "cpp": [
            "clang++",
            "-std=c++20",
            "-O3",
            "-DNDEBUG",
            "-mcpu=native"
            if platform.machine() in ("arm64", "aarch64")
            else "-march=native",
            "-flto",
            "worker.cpp",
            "-o",
            str(out / "cpp"),
        ],
        "rust": [
            "rustc",
            "--edition=2021",
            "-Copt-level=3",
            "-Ctarget-cpu=native",
            "-Ccodegen-units=1",
            "-Clto=fat",
            "worker.rs",
            "-o",
            str(out / "rust"),
        ],
        "blood": [
            "blood",
            "build",
            "--release",
            "--opt",
            "3",
            "--lto",
            "full",
            "-o",
            str(out / "blood"),
        ],
        "oracle": ["clang", "-O2", "oracle.c", "-o", str(out / "oracle")],
    }
    with tempfile.TemporaryDirectory() as cache:
        for name, cmd in flags.items():
            env = {
                **os.environ,
                "XDG_CACHE_HOME": cache,
                "BLOOD_DB": cache + "/blood-db",
            }
            sp.run(
                cmd,
                cwd=SRC / "blood" if name == "blood" else SRC,
                env=env,
                check=True,
                timeout=180,
            )
    versions = {
        exe: sp.check_output(
            [exe, "--version"], text=True, stderr=sp.STDOUT
        ).splitlines()[0]
        for exe in ("clang++", "rustc", "blood", "node")
    }
    versions["python"] = sys.version.splitlines()[0]
    info = {
        "commands": {k: v[:-1] + [k] for k, v in flags.items()},
        "versions": versions,
        "sha256": {k: digest(out / k) for k in flags},
        "host": platform.platform(),
        "arch": platform.machine(),
    }
    if sys.platform == "darwin":
        info.update(
            {
                key: sp.check_output(["sysctl", "-n", key], text=True).strip()
                for key in ["machdep.cpu.brand_string", "hw.memsize"]
            }
        )
    write(out / "build.json", info)
    return out


@contextmanager
def worker(bins, lang):
    cmd = {
        "js": ["node", SRC / "worker.mjs"],
        "python": [sys.executable, "-IB", SRC / "worker.py"],
    }.get(lang, [bins / lang])
    proc = sp.Popen(cmd, stdin=sp.PIPE, stdout=sp.PIPE, bufsize=0)
    try:
        yield proc
        proc.stdin.close()
        require(
            proc.wait(timeout=5) == 0 and proc.stdout.read() == b"",
            "unconsumed output or abnormal exit",
        )
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        proc.stdin.close()
        proc.stdout.close()


def jobs(case, seed, small=False):
    """Same work at both queue depths. Vary per-job size, hold total fixed."""
    if case not in CASES:
        raise ValueError(case)
    k = "bins" if case.endswith("bins") else "backlog"
    p = "long_" if case.startswith("long-") else ""
    n = PARAM[p + "events"] if not small else 65536
    count = (
        PARAM["jobs"] if case.startswith("queue") else PARAM["long_jobs"] if p else 1
    )
    rng = random.Random(seed)
    sizes = [n // count] * count
    if case.startswith("queue"):
        sizes = [n // count // 2, n // count * 3 // 2] * (count // 2)
        rng.shuffle(sizes)
    return [(i, k, rng.getrandbits(32), v) for i, v in enumerate(sizes)]


def dispatch(proc, requests, depth):
    """Admit until the FIFO is full. Release each credit on receipt of a line."""
    messages = [f"{i} {k} {seed} {n}\n".encode() for i, k, seed, n in requests]
    require(1 <= depth <= 32 and messages, "bad window")
    pending = collections.deque()
    results = []
    buf = bytearray()
    sent = 0
    with selectors.DefaultSelector() as selector:
        selector.register(proc.stdout, selectors.EVENT_READ)
        start = now()
        while len(results) < len(messages):
            while sent < len(messages) and len(pending) < depth:
                pending.append((sent, now() - start))
                require(
                    proc.stdin.write(messages[sent]) == len(messages[sent]),
                    "short request",
                )
                sent += 1
            require(selector.select(30), "worker timeout")
            chunk = os.read(proc.stdout.fileno(), 8192)
            received = now() - start
            require(chunk, "worker EOF")
            buf.extend(chunk)
            while (end := buf.find(b"\n")) >= 0:
                require(pending, "unsolicited answer")
                index, admitted = pending.popleft()
                results.append((index, admitted, received, bytes(buf[:end])))
                del buf[: end + 1]
            require(len(buf) < 128, "oversized reply")
    require(not buf and not pending, "partial response")
    rows = []
    for i, admitted, received, line in results:
        ident, value = map(int, line.split())
        require(ident == requests[i][0], "FIFO violation")
        rows.append([ident, admitted, received, value])
    return start, rows


def answers(rows):
    return [r[3] for r in rows]


def prepare(bins, requests):
    with worker(bins, "oracle") as ref:
        return answers(dispatch(ref, requests, 1)[1])


def schedule():
    for index, seed in enumerate(PARAM["seeds"]):
        cases = list(CASES)
        random.Random(seed).shuffle(cases)
        for case in cases:
            langs = [l for l in LANGS if l != "python" or not case.startswith("long-")]
            random.Random("E44-" + case).shuffle(langs)
            for lang in langs[index:] + langs[:index]:
                yield seed, case, lang


def warmup(bins):
    # Warm both paths with fresh jobs, including the JS optimizing compiler.
    tasks = [(i, k, i * 919, 32768) for i, k in enumerate(["backlog", "bins"] * 8)]
    return tasks, prepare(bins, tasks)


def bench(root, calibrate=False):
    check_hold()
    root = root.resolve()
    root.mkdir()
    write(root / "method.json", {"sha256": fingerprint()})
    bins = build(root / "bin")
    warm, expected = warmup(bins)
    tests = list(schedule())
    if calibrate:
        tests = [row for row in tests if row[0] == PARAM["seeds"][0]]
    inputs = {}
    for seed, case, _ in tests:
        key = seed, case
        if key not in inputs:
            jobs_in = jobs(case, seed)
            inputs[key] = prepare(bins, jobs_in)
    write(root / "oracle.json", {f"{s}-{c}": v for (s, c), v in inputs.items()})
    write(root / "schedule.json", tests)
    (root / "cells").mkdir()
    with nullcontext() if calibrate else meter(root) as m:
        for seed, case, lang in tests:
            label = f"{seed}-{case}-{lang}"
            labels = {"language": lang, "case": case, "seed": str(seed)}
            deadline = (
                PARAM["long_slot_s" if case.startswith("long-") else "slot_s"] * NS
            )
            requests = jobs(case, seed)
            depth = 32 if case == "queue32" else 1
            with worker(bins, lang) as proc:
                require(
                    answers(dispatch(proc, warm, 1)[1]) == expected, "warmup mismatch"
                )
                if not calibrate:
                    time.sleep(1.25)
                with nullcontext() if calibrate else m.capture(label, labels):
                    start, rows = dispatch(proc, requests, depth)
                    if not calibrate:
                        time.sleep(max(0, (start + deadline - now()) / NS))
                    wake = now()
            correct = answers(rows) == inputs[seed, case]
            write(
                root / "cells" / (label + ".json"),
                {
                    "labels": labels,
                    "start": start,
                    "slot_ns": deadline,
                    "wake": wake,
                    "rows": rows,
                    "correct": correct,
                    "calibration": calibrate,
                },
            )
            print(label, round(rows[-1][2] / 1e6, 3), "ms", correct, flush=True)
            require(correct, "incorrect output")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--calibrate", action="store_true")
    args = p.parse_args()
    bench(args.out, args.calibrate)

"""Frozen inputs, matched schedule and launch checks for the local queue consumer."""

import hashlib
import json
import os
import platform
import shutil
import subprocess as sp
from datetime import datetime
from pathlib import Path

import agent
import protocol
from audit import load, require
from grader import image_id
from meter import MACMON_SHA, digest
from runtime import PARAM

from . import HERE, ROOT
from .deployment import ORDER, SPEC

RECEIPT = ROOT / "results/e44b/preflight/method.json"


def groups():
    # One row and one column per model in the three-period Latin square.
    for i, seed in enumerate(PARAM["seeds"]):
        for key in ORDER[i:] + ORDER[:i]:
            yield seed, key


def schedule(seed):
    return [(s, task, lang) for s, task, lang in agent.plan() if s == seed]


def method():
    pilot = protocol.fingerprint()
    require(pilot == SPEC["pilot"], "E44 method changed")
    files = sorted([*HERE.glob("*.py"), HERE / "experiment.toml"])
    files += [
        ROOT / "scripts" / name
        for name in ("verify-44-blood.py", "analyze-44-blood.py", "e44_evidence.py")
    ]
    inputs = {p.relative_to(ROOT).as_posix(): digest(p) for p in files}
    inputs["tools/e44"] = pilot
    sha = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
    return {"sha256": sha, "inputs": inputs}


def admission(entries, clock):
    jobs = [item for item in entries if item["id"] == SPEC["id"]]
    require(len(jobs) == 1, "E44b missing or duplicated")
    job = jobs[0]
    by_id = {item["id"]: item["status"] for item in entries}
    require(clock >= SPEC["not_before"], "before the registered night window")
    require(
        job["status"] == "running" and job["needs_lab"] is False,
        "E44b not claimed locally",
    )
    require(
        job["depends_on"] == ["exp44"] and by_id["exp44"] == "done", "pilot not closed"
    )
    require(
        {k for k, v in by_id.items() if v == "running"} == {SPEC["id"]},
        "another run",
    )


def idle():
    # Other worktrees have independent queues but may use this Mac as a client.
    listing = sp.check_output(
        ["git", "worktree", "list", "--porcelain"], cwd=ROOT, text=True
    )
    for line in listing.splitlines():
        if line.startswith("worktree "):
            path = Path(line[9:]).resolve()
            queue = path / "experiments_queue.jsonl"
            if path != ROOT and queue.exists():
                for raw in queue.read_text().splitlines():
                    if raw.strip():
                        item = json.loads(raw)
                        require(
                            item["status"] != "running",
                            f"other queue active: {item['id']}",
                        )
    for args in (["-f", "run-queue"], ["-x", "llama-server"]):
        result = sp.run(["pgrep", *args], capture_output=True, check=False)
        require(
            result.returncode == 1 and not result.stderr,
            f"busy or inaccessible: {args[-1]}",
        )


def power():
    require(
        "AC Power" in sp.check_output(["pmset", "-g", "batt"], text=True), "AC required"
    )


def host():
    require(
        (platform.system(), platform.machine()) == ("Darwin", "arm64"), "Mac required"
    )
    require(platform.python_version() == "3.12.16", "different controller runtime")
    power()
    idle()
    for binary, sha in SPEC["binaries"].items():
        path = shutil.which(binary)
        require(
            path is not None and digest(Path(path)) == sha, f"binary drift {binary}"
        )
    require(digest(Path(os.environ["MACMON"])) == MACMON_SHA, "sensor drift")
    require(image_id() == SPEC["image"], "judge drift")
    return {
        "os": platform.mac_ver()[0],
        "python": platform.python_version(),
        "chip": sp.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip(),
        "memory_bytes": int(sp.check_output(["sysctl", "-n", "hw.memsize"], text=True)),
        "binaries": SPEC["binaries"],
        "image": SPEC["image"],
        "macmon": MACMON_SHA,
    }


def check_time_and_queue():
    entries = [
        json.loads(s)
        for s in (ROOT / "experiments_queue.jsonl").read_text().splitlines()
        if s.strip()
    ]
    admission(entries, datetime.now().astimezone())
    power()


def frozen():
    current = method()
    require(current == load(RECEIPT), "E44b inputs changed after freeze")
    return current

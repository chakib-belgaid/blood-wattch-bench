"""Bind comparison, model hashes, controls, prepared hosts and placement before scoring."""

import json
import os
import platform
import shutil
import subprocess as sp
from datetime import datetime
from pathlib import Path

from audit import load, require
from grader import grade
from meter import MACMON_SHA, digest
from tasks import TASKS, suite

from tools.e44b import plan as prior
from tools.e44b.replay import challenge

from . import HERE, LAB, PREFLIGHT, ROOT, judge
from .deployment import SPEC, identity
from .workload import LANGUAGES, agent_plan, hashed, question, worker_plan

RECEIPT = PREFLIGHT / "method.json"
ID = "exp44c"
NOT_BEFORE = datetime.fromisoformat("2026-12-28T21:00:00+01:00")
RATTLE_REVISION = "3237c1496bb7566637d2bacf51c67d8c984d4e56"


def night(clock):
    require(clock.tzinfo is not None and clock >= NOT_BEFORE, "before the agreed night")


def validate_target(doc, manifest_sha):
    require(
        doc["target"] == manifest_sha and not manifest_sha.startswith("sha256:"),
        "different native environment",
    )
    require(
        doc["system"] == "Linux"
        and doc["arch"] == "x86_64"
        and doc["avx2"]
        and doc["rattle_revision"] == RATTLE_REVISION,
        "unexpected target or compiler revision",
    )
    require(doc["broker_core"] != doc["worker_core"], "workers share physical core")
    night(datetime.fromisoformat(doc["prepared_at"]))


def client():
    prior.idle()
    prior.power()
    require(
        (platform.system(), platform.machine()) == ("Darwin", "arm64")
        and platform.python_version() == "3.12.16",
        "wrong client",
    )
    binaries = SPEC["binaries"]
    for name, expected in binaries.items():
        p = shutil.which(name)
        require(p and digest(Path(p)) == expected, f"binary drift {name}")
    require(digest(Path(os.environ["MACMON"])) == MACMON_SHA, "different adapter")
    return {
        "os": platform.mac_ver()[0],
        "python": platform.python_version(),
        "binaries": binaries,
        "libraries": {
            p.name: digest(p)
            for p in sorted(Path(shutil.which("llama-server")).parent.glob("*.dylib"))
            if not p.is_symlink()
        },
        "macmon": MACMON_SHA,
        "chip": sp.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip(),
        "memory_bytes": int(sp.check_output(["sysctl", "-n", "hw.memsize"], text=True)),
    }


def server(key, target):
    return {**identity(key), "target": target}


def require_controls(doc, target):
    require(
        doc["target"] == target and doc["probe"] == judge.ISOLATION,
        "different controls",
    )
    require(
        doc["syntax_card"].get("output") == "0\n12\n34\n", "unusable Rattle syntax card"
    )
    for task in TASKS:
        cases = challenge.challenge(task)
        require(
            doc["challenge"][task]
            == {
                "cases": 1000,
                "output_sha256": hashed(
                    [str(challenge.alternate(task, x)) for x in cases]
                ),
            },
            "challenge control",
        )
    found = set()
    for c in doc["checks"]:
        ok = c["observed"]
        lang = c["lang"]
        task = c["task"]
        require(
            ok["isolation"] == judge.ISOLATION
            and ok["target"] == target
            and ok["submitted_sha256"]
            == hashed(judge.payload(lang, c["source"], suite(task))),
            "wrong control",
        )
        require(
            ok["verdict"] == c["expected"]
            and grade(task, ok, suite(task)) == (ok["verdict"], ok["feedback"]),
            "control failure",
        )
        found.add((lang, task, c["expected"]))
    expected = {(l, "backlog", v) for l in LANGUAGES for v in ("pass", "public")}
    expected |= {
        (l, "backlog", "compile" if l not in ("js", "python") else "execution")
        for l in LANGUAGES
    }
    expected |= {("rattle", t, "pass") for t in TASKS}
    require(
        expected == found and len(found) == len(doc["checks"]), "incomplete controls"
    )


def admission(entries):
    lookup = {r["id"]: r for r in entries}
    require(len(lookup) == len(entries), "duplicate queue rows")
    require(
        [r["id"] for r in entries if r["status"] == "running"] == [ID],
        "queue not exclusively claimed",
    )
    require(
        lookup[ID]["depends_on"] == ["exp44b"] and lookup["exp44b"]["status"] == "done",
        "predecessor open",
    )
    require(lookup["exp44d"]["status"] == "proposed", "energy follow-up changed")


def active():
    night(datetime.now().astimezone())
    admission(
        [
            json.loads(s)
            for s in (ROOT / "experiments_queue.jsonl").read_text().splitlines()
            if s.strip()
        ]
    )
    prior.power()


def active_files():
    upstream = prior.frozen()
    files = [
        f
        for p in (HERE, LAB)
        for f in p.iterdir()
        if f.is_file() and not f.name.startswith(".")
    ]
    files += [
        ROOT / "tests/test_e44_agent.py",
        ROOT / "experiments/exp44c.md",
        ROOT / "scripts/check-run.py",
        ROOT / "image/rootfs/usr/local/bin/wattch-lab",
        ROOT / "tools/e34-build/lab-build-rattle.sh",
    ]
    files += [
        PREFLIGHT / name
        for name in (
            "client.json",
            "meter.json",
            "controls.json",
            "target.json",
            "workers.json",
            "model-controls.json",
        )
    ]
    return {
        "prior": upstream["sha256"],
        **{p.relative_to(ROOT).as_posix(): digest(p) for p in sorted(files)},
    }


def freeze():
    from .preflight import validate

    target = load(PREFLIGHT / "target.json")["target"]
    require_controls(load(PREFLIGHT / "controls.json"), target)
    validate(load(PREFLIGHT / "model-controls.json"), target)
    validate_target(load(PREFLIGHT / "target.json"), digest(LAB / "manifest.json"))
    smoke = load(PREFLIGHT / "workers.json")
    require(
        smoke["build"]["rattle_proofs"] is False and smoke["build"]["arch"] == "x86_64",
        "wrong build",
    )
    manifest = load(LAB / "manifest.json")
    require(
        manifest["bench/opt/rattle/rattle"] == smoke["build"]["rattle_compiler"]
        and all(
            manifest["artifacts/bin/" + k] == v
            for k, v in smoke["build"]["sha256"].items()
        ),
        "different control binaries",
    )
    require(
        manifest["check-output.json"] == digest(PREFLIGHT / "workers.json"),
        "changed controls",
    )
    require(
        {tuple(x[:3]) for x in smoke["smoke"]}
        == {(l, d, 50) for l in LANGUAGES for d in (1, 32)}
        and len({x[3] for x in smoke["smoke"]}) == 1,
        "worker controls",
    )
    require(
        load(PREFLIGHT / "meter.json") == load(prior.RECEIPT.with_name("meter.json")),
        "meter drift",
    )
    require(
        len(agent_plan()) == 216 and len(worker_plan()) == 102, "wrong schedule size"
    )
    inputs = active_files()
    spec = {
        "target": target,
        "inputs": inputs,
        "workers": worker_plan(),
        "agents": agent_plan(),
        "cases": {t: hashed([suite(t), challenge.challenge(t)]) for t in TASKS},
        "prompts": {
            f"{t}-{l}": hashed(question(t, l)) for l in LANGUAGES for t in TASKS
        },
    }
    return {**spec, "sha256": hashed(spec)}


def frozen():
    receipt = load(RECEIPT)
    require(receipt["inputs"] == active_files(), "inputs changed after freeze")
    require(
        receipt["sha256"]
        == hashed({k: v for k, v in receipt.items() if k != "sha256"}),
        "invalid receipt",
    )
    return receipt


if __name__ == "__main__":
    from meter import write

    record = freeze()
    write(RECEIPT, record)
    print(record["sha256"])

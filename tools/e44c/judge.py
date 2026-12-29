"""One new container per answer, with only source and inputs on stdin."""

import json
import re
import subprocess as sp
import uuid

import grader
from audit import require
from meter import now
from tasks import suite

from tools.e44.judge.inside import COMMANDS
from tools.e44b.source import skipped

from . import HERE
from .compile_rattle import build_command
from .workload import extract, hashed

RATTLE_MAIN = """
#[unconfined]
fn main() {
    for line in std::io::stdin().lines() {
        let line = line.unwrap();
        let mut xs: Vec<u64> = Vec::new();
        for token in line.split_whitespace().skip(1) {
            xs.push(token.parse().unwrap());
        }
        let answer = solve(&xs);
        println!("{}", answer);
    }
}
"""

ISOLATION = {
    "uid": 65534,
    "gid": 65534,
    "capabilities": 0,
    "root": "ro",
    "network": ["lo"],
    "nnp": True,
}
COMMANDS6 = {
    **COMMANDS,
    "rattle": ("main.rt", build_command("main.rt", "solution"), ["./solution"]),
}
SSH = [
    "ssh",
    "-T",
    "-o",
    "BatchMode=yes",
    "-o",
    "StrictHostKeyChecking=yes",
    "-o",
    "ConnectTimeout=6",
    "benchmark-judge.invalid",
]


def program():
    # One trusted bootstrap, identical in Docker controls and the testbed bundle.
    return (
        HERE / "inside.py"
    ).read_text() + f"\nprint(json.dumps(main({COMMANDS6!r})))\n"


def payload(lang, source, cases):
    prefix, suffix = ("", RATTLE_MAIN) if lang == "rattle" else grader.WRAP[lang]
    return {
        "language": lang,
        "source": prefix + source + "\n" + suffix,
        "stdin": "".join(" ".join(map(str, [len(xs), *xs])) + "\n" for xs in cases),
    }


def invoke(target, spec):
    name = "e44c-" + uuid.uuid4().hex
    if target.startswith("sha256:"):
        require(
            re.fullmatch(r"sha256:[0-9a-f]{64}", target),
            "immutable Docker image required",
        )
        cmd = [
            "docker",
            "run",
            "-i",
            "--rm",
            "--pull=never",
            "--platform=linux/amd64",
            "--name",
            name,
            "--network=none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--pids-limit=64",
            "--memory=1536m",
            "--memory-swap=1536m",
            "--cpus=1",
            "--user=65534:65534",
            "--tmpfs=/work:rw,exec,nosuid,nodev,size=160m,mode=1777",
            "--tmpfs=/tmp:rw,exec,nosuid,nodev,size=384m,mode=1777",
            "--ulimit",
            "nofile=256:256",
            "--log-driver=none",
            target,
            "python3",
            "-IB",
            "-c",
            program(),
        ]
    else:
        require(
            re.fullmatch(r"[a-f0-9]{64}", target), "invalid sealed testbed identifier"
        )
        # No model or task string enters a remote command or a privileged script.
        cmd = [*SSH, "sudo", "-n", "/mnt/e44c/judge-once", target, name]
    try:
        p = sp.run(
            cmd,
            input=json.dumps(spec).encode(),
            capture_output=True,
            timeout=45,
            check=False,
        )
    except sp.TimeoutExpired:
        if target.startswith("sha256:"):
            sp.run(
                ["docker", "rm", "-f", name],
                timeout=10,
                capture_output=True,
                check=False,
            )
        raise
    if p.returncode or len(p.stdout) > 500000:
        raise RuntimeError(
            f"judge infrastructure failure {p.returncode}, {p.stderr[:500]!r}"
        )
    doc = json.loads(p.stdout)
    require(
        (doc if spec.get("probe") else doc["isolation"]) == ISOLATION, "isolation drift"
    )
    return doc


def evaluate(target, lang, task, text):
    source = extract(text)
    if source is None:
        return skipped("format", "Provide exactly one complete function.")
    cases = suite(task)
    start = now()
    data = payload(lang, source, cases)
    result = invoke(target, data)
    elapsed = now() - start
    verdict, feedback = grader.grade(task, result, cases)
    return dict(
        result,
        source=source,
        verdict=verdict,
        feedback=feedback,
        sandbox_ns=elapsed,
        submitted_sha256=hashed(data),
        target=target,
    )

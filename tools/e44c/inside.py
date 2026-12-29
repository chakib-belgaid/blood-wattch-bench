"""The offline, disposable judge. Expected values stay with the client."""

import json
import os
import resource
import signal
import subprocess as sp
import sys
import tempfile
import time
from pathlib import Path


def isolation():
    state = dict(
        line.split(":", 1)
        for line in Path("/proc/self/status").read_text().splitlines()
        if ":" in line
    )
    interfaces = sorted(
        s.split(":")[0].strip()
        for s in Path("/proc/net/dev").read_text().splitlines()[2:]
    )
    # Docker Desktop's kernel adds down tunnel devices even to --network=none.
    # Reject any enabled external interface or IPv4 route off the loopback.
    net = [
        name
        for name in interfaces
        if name == "lo"
        or int(Path("/sys/class/net", name, "flags").read_text(), 16) & 1
    ]
    routes = Path("/proc/net/route").read_text().splitlines()[1:]
    if (
        os.getuid() != 65534
        or os.getgid() != 65534
        or os.getcwd() != "/work"
        or not os.statvfs("/").f_flag & os.ST_RDONLY
        or int(state["CapEff"], 16)
        or int(state["CapBnd"], 16)
        or int(state["NoNewPrivs"]) != 1
        or net != ["lo"]
        or any(line.split()[0] != "lo" for line in routes)
        or any(Path("/work").iterdir())
    ):
        raise SystemExit("refusing to evaluate outside an isolated worker")
    return {
        "uid": os.getuid(),
        "gid": os.getgid(),
        "capabilities": 0,
        "root": "ro",
        "network": net,
        "nnp": True,
    }


def step(cmd, data, seconds):
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        start = time.monotonic_ns()
        child = sp.Popen(
            cmd,
            stdin=sp.PIPE,
            stdout=out,
            stderr=err,
            start_new_session=True,
            close_fds=True,
        )
        try:
            child.communicate(input=data, timeout=seconds)
            status = child.returncode
        except sp.TimeoutExpired:
            os.killpg(child.pid, signal.SIGKILL)
            child.wait()
            status = "timeout"
        elapsed = time.monotonic_ns() - start
        out.seek(0)
        err.seek(0)
        return status, elapsed, out.read(65537), err.read(2000)


def main(commands):
    conf = isolation()
    spec = json.load(sys.stdin)
    if spec.get("probe") is True:
        return conf
    resource.setrlimit(resource.RLIMIT_FSIZE, (64 * 1024**2, 64 * 1024**2))
    file, compiler, program = commands[spec["language"]]
    Path(file).write_text(spec["source"])
    if spec["language"] == "blood":
        Path("package.blood").write_text(
            'Package { name: "judge", entry: "judge.main" }\n'
        )
    result = {"build_ns": 0, "run_ns": 0, "isolation": conf}
    if compiler:
        status, result["build_ns"], stdout, stderr = step(compiler, b"", 25)
        if status:
            text = (stderr or stdout[:2000]).decode("utf8", "replace")
            return dict(result, stage="build", status=status, diagnostic=text)
    status, result["run_ns"], answer, _ = step(program, spec["stdin"].encode(), 4)
    if status or len(answer) > 65536:
        return dict(result, stage="run", status=status or "output_limit")
    return dict(
        result, stage="output", status=0, output=answer.decode("utf8", "replace")
    )

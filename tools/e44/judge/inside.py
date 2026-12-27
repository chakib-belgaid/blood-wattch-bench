"""Entry point executed ONLY inside an offline, disposable container."""

import json
import os
import resource
import signal
import subprocess as sp
import sys
import time
from pathlib import Path

# Every filename and command is fixed by the harness. No code in a shell command.
COMMANDS = {
    "blood": (
        "main.blood",
        ["blood", "build", "--release", "--opt", "2", "-o", "/work/solution"],
        ["./solution"],
    ),
    "rust": (
        "main.rs",
        ["rustc", "--edition=2021", "-O", "main.rs", "-o", "solution"],
        ["./solution"],
    ),
    "cpp": (
        "main.cpp",
        ["g++", "-std=c++20", "-O2", "main.cpp", "-o", "solution"],
        ["./solution"],
    ),
    "js": ("main.cjs", [], ["node", "main.cjs"]),
    "python": ("main.py", [], ["python3", "-IB", "main.py"]),
}


def stage(cmd, data, seconds):
    start = time.monotonic_ns()
    with Path("stdout").open("wb") as out, Path("stderr").open("wb") as err:
        child = sp.Popen(
            cmd, stdin=sp.PIPE, stdout=out, stderr=err, start_new_session=True
        )
        try:
            child.communicate(input=data, timeout=seconds)
            status = child.returncode
        except sp.TimeoutExpired:
            os.killpg(child.pid, signal.SIGKILL)
            child.wait()
            status = "timeout"
    end = time.monotonic_ns()
    return status, end - start


def main():
    if (
        os.getuid() != 65534
        or os.getcwd() != "/work"
        or not Path("/.dockerenv").exists()
    ):
        raise SystemExit("use the isolated worker")
    resource.setrlimit(resource.RLIMIT_FSIZE, (64 * 1024**2, 64 * 1024**2))
    spec = json.load(sys.stdin)
    file, compiler, program = COMMANDS[spec["language"]]
    Path(file).write_text(spec["source"])
    if spec["language"] == "blood":
        Path("package.blood").write_text(
            'Package { name: "judge", entry: "judge.main" }\n'
        )
    result = {"build_ns": 0, "run_ns": 0}
    if compiler:
        status, result["build_ns"] = stage(compiler, b"", 25)
        if status:
            with Path("stderr").open("rb") as err, Path("stdout").open("rb") as out:
                text = (err.read(2000) or out.read(2000)).decode("utf8", "replace")
            return dict(result, stage="build", status=status, diagnostic=text)
    status, result["run_ns"] = stage(program, spec["stdin"].encode(), 4)
    if status:
        return dict(result, stage="run", status=status)
    with Path("stdout").open("rb") as f:
        answer = f.read(65537)
    if len(answer) > 65536:
        return dict(result, stage="run", status="output_limit")
    return dict(
        result, stage="output", status=0, output=answer.decode("utf8", "replace")
    )


if __name__ == "__main__":
    print(json.dumps(main()))

"""One real Wattch MCP window per trial. Preserve the macmon clock separately."""

import hashlib
import json
import os
import select
import subprocess as sp
import tempfile
import threading
import time
from contextlib import ExitStack, contextmanager
from datetime import datetime
from pathlib import Path

from protocol import check_hold

NS = 1_000_000_000
now = time.monotonic_ns
MACMON_SHA = "9e55b6ca4d2c14ded8df460216fd2c94150b61cf3054de4c23b093175d6819c7"


def write(path, obj):
    with path.open("x") as f:
        json.dump(obj, f, sort_keys=True, allow_nan=False, indent=2)
        f.write("\n")


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def close(proc):
    if proc.stdin:
        proc.stdin.close()
    else:
        proc.terminate()
    try:
        proc.wait(timeout=5)
    except sp.TimeoutExpired:
        proc.kill()
        proc.wait()
    if proc.stdout:
        proc.stdout.close()


class MCP:
    def __init__(self, process):
        self.p = process
        self.seq = 0
        self.server = self.call(
            "initialize",
            {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "e44", "version": "1"},
            },
        )["serverInfo"]
        self.call("notifications/initialized", {}, notify=True)
        if self.server["name"] != "wattch-mcp" or self.server["version"] != "0.6.2":
            raise ValueError(self.server)
        sources = self.tool("sources")
        if sources["daemon"]["name"] != "e44-macmon" or sources["source_count"] != 3:
            raise ValueError(sources)

    def call(self, method, params, notify=False):
        self.seq += 1
        doc = {"jsonrpc": "2.0", "method": method, "params": params}
        if not notify:
            doc["id"] = self.seq
        self.p.stdin.write(json.dumps(doc).encode() + b"\n")
        self.p.stdin.flush()
        if notify:
            return
        if not select.select([self.p.stdout], [], [], 25)[0]:
            raise TimeoutError(method)
        msg = json.loads(self.p.stdout.readline(1048577))
        if msg.get("id") != self.seq or "error" in msg:
            raise RuntimeError(msg)
        return msg["result"]

    def tool(self, tool, **args):
        reply = self.call("tools/call", {"name": "wattch_" + tool, "arguments": args})
        if reply.get("isError"):
            raise RuntimeError(reply["content"])
        return reply["structuredContent"]

    @contextmanager
    def capture(self, name, labels):
        start = self.tool("capture_start", run_id=name, interval_ms=20, labels=labels)
        try:
            time.sleep(0.15)
            yield
        finally:
            time.sleep(0.15)
            stop = self.tool("capture_stop", capture_id=start["capture_id"])
            run = f"runs/{name}"
            report = self.tool("inspect", run=run)
            valid = self.tool("validate", run=run)
            if not (
                valid["valid"]
                and report["valid"]
                and report["trace_valid"]
                and stop["tail_complete"]
                and report["events"] == 2
                and report["samples"] > 0
                and all(
                    w
                    == "do not sum nested or independent sources unless an offline measurement boundary proves disjointness"
                    for w in report["warnings"]
                )
                and all(src["sequence_gaps"] == 0 for src in report["per_source"])
            ):
                raise ValueError(report)
            report.pop("run_dir", None)
            write(self.root / run / "inspection.json", report)


def record(stream, pipe, path, ready, errors):
    try:
        with path.open("x", buffering=1) as f:
            for n, line in enumerate(stream, 1):
                received, wall = now(), time.time_ns()
                x = json.loads(line)
                utc = round(datetime.fromisoformat(x["timestamp"]).timestamp() * NS)
                lag = wall - utc
                row = {
                    k: x.get(k)
                    for k in (
                        "timestamp",
                        "battery_plugged",
                        "battery_charging",
                        "cpu_power",
                        "gpu_power",
                        "temp",
                        "cpu_active_ratio",
                        "gpu_active_ratio",
                    )
                }
                row.update(n=n, t=received - lag, lag_ns=lag)
                f.write(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n")
                pipe.write(
                    json.dumps([row["cpu_power"], row["gpu_power"], n]).encode() + b"\n"
                )
                pipe.flush()
                if n >= 3:
                    ready.set()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        errors.append(exc)
        ready.set()


@contextmanager
def meter(root):
    check_hold()
    root = root.resolve()
    macmon = Path(os.environ["MACMON"])
    if digest(macmon) != MACMON_SHA:
        raise ValueError("unexpected macmon build")
    (root / "runs").mkdir()
    with ExitStack() as stack:
        sock = (
            Path(stack.enter_context(tempfile.TemporaryDirectory(dir="/tmp")))
            / "e.sock"
        )
        daemon = sp.Popen(["e44-macmon", sock], stdin=sp.PIPE)
        stack.callback(close, daemon)
        sampler = sp.Popen(
            [macmon, "pipe", "-i", "100", "-s", "288000"], stdout=sp.PIPE
        )
        ready, errors = threading.Event(), []
        thread = threading.Thread(
            target=record,
            args=(sampler.stdout, daemon.stdin, root / "samples.jsonl", ready, errors),
        )
        thread.start()
        stack.callback(thread.join, 5)
        stack.callback(close, sampler)
        if not ready.wait(8) or errors or not sock.exists():
            raise RuntimeError(("recorder startup", errors))
        p = sp.Popen(
            [
                "wattch-mcp",
                "--socket",
                sock,
                "--workspace-root",
                root,
                "--runs-dir",
                root / "runs",
            ],
            stdin=sp.PIPE,
            stdout=sp.PIPE,
        )
        stack.callback(close, p)
        client = MCP(p)
        client.root = root
        write(
            root / "meter.json",
            {
                "server": client.server,
                "macmon_sha256": MACMON_SHA,
                "period_ms": 100,
                "poll_ms": 20,
            },
        )
        yield client
        if errors or not thread.is_alive():
            raise RuntimeError(("recorder died", errors))


if __name__ == "__main__":
    import sys

    root = Path(sys.argv[1])
    root.mkdir()
    with meter(root) as m:
        with m.capture("check", {"stage": "unscored"}):
            a = now()
            time.sleep(2)
            b = now()
        write(root / "window.json", [a, b])

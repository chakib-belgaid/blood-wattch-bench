"""Offline-only. Replay the raw Wattch stream against the timestamped sensor rows."""

import json
import math
import struct
from bisect import bisect_right
from itertools import pairwise
from pathlib import Path
from statistics import median

NS = 1_000_000_000


def require(test, why):
    if not test:
        raise ValueError(why)


def load(path):
    return json.loads(Path(path).read_bytes())


def frames(path, kind):
    with path.open("rb") as f:
        i = 0
        while header := f.read(16):
            require(len(header) == 16, "short WCH header")
            magic, major, minor, typ, flags, size = struct.unpack("<4sHHHHI", header)
            require(
                (magic, major, minor, typ, flags) == (b"WCH0", 0, 4, kind, 0)
                and 0 < size <= 16 * 1024**2,
                "WCH frame",
            )
            raw = f.read(size)
            require(len(raw) == size, "short WCH payload")
            batch = json.loads(raw)
            require(
                batch["batch_sequence_no"] == i
                and batch["run_id"] == path.parent.name
                and batch["node_id"] == "local",
                "batch identity",
            )
            i += 1
            yield batch


class Trace:
    def __init__(self, root):
        self.root = Path(root)
        self.rows = [
            json.loads(line)
            for line in (self.root / "samples.jsonl").read_bytes().splitlines()
        ]
        self.times = [r["t"] for r in self.rows]
        require(all(a < b for a, b in pairwise(self.times)), "sensor clock reversed")
        require(all(r["n"] == i for i, r in enumerate(self.rows, 1)), "sensor row gap")

    def verify(self, name, labels):
        run = self.root / "runs" / name
        report = load(run / "inspection.json")
        terminal = load(run / "mcp-capture-terminal.json")
        capture = load(run / "mcp-capture.json")
        manifest = load(run / "manifest.json")
        require(
            report["valid"]
            and report["trace_valid"]
            and terminal["state"] == "complete"
            and terminal["tail_complete"]
            and terminal["termination_reason"] == "stopped",
            "incomplete MCP capture",
        )
        require(
            capture["capture_id"] == terminal["capture_id"]
            and all(x["run_id"] == name for x in (capture, terminal, manifest, report)),
            "MCP lifecycle identity",
        )
        require(
            report["labels"]
            == manifest["labels"]
            == {
                **labels,
                "wattch.clock_instance_id": manifest["clock_instance_id"],
                "wattch.mcp.capture_id": capture["capture_id"],
            },
            "labels differ",
        )
        sources = load(run / "sources.json")
        require(
            sources == manifest["sources"]
            and len(sources) == 3
            and report["clock_instance_id"] == manifest["clock_instance_id"],
            "descriptor or clock mismatch",
        )
        for i, (s, field) in enumerate(
            zip(sources, ("cpu_power", "gpu_power", "sample_number"), strict=True), 1
        ):
            require(
                s["backend"] == "e44-macmon"
                and s["local_source_id"] == i
                and s["source_path"] == "pipe/" + field,
                "wrong source",
            )
            if i < 3:
                require(
                    s["unit"] == "WATT"
                    and s["temporality"] == "GAUGE"
                    and s["evidence_class"] == "TOOL_DERIVED_ESTIMATE",
                    "wrong power metadata",
                )
        events = [e for b in frames(run / "events.trace.wch", 11) for e in b["events"]]
        for event, edge in zip(events, ("start", "end"), strict=True):
            require(
                event["kind"] == "WATTCH_WINDOW_" + edge.upper()
                and event["monotonic_ns"] == terminal[edge + "_monotonic_ns"]
                and event["event_id"] == terminal[edge + "_event_id"]
                and event["run_id"] == name,
                "window mismatch",
            )
        nums = []
        stamps = []
        batches = 0
        for batch in frames(run / "raw.trace.wch", 10):
            batches += 1
            rows = batch["samples"]
            if not rows:
                continue
            require(
                [r["source_id"] for r in rows] == [1, 2, 3]
                and all(
                    r["sequence_no"] == len(nums)
                    and r["monotonic_ns"] == rows[0]["monotonic_ns"]
                    for r in rows
                ),
                "broken sensor frame",
            )
            cpu, gpu, n = (r["value"]["value"] for r in rows)
            require(
                isinstance(n, int) and 1 <= n <= len(self.rows), "invalid sensor link"
            )
            src = self.rows[n - 1]
            require(
                math.isclose(cpu, src["cpu_power"], rel_tol=1e-14)
                and math.isclose(gpu, src["gpu_power"], rel_tol=1e-14),
                "power not reproduced",
            )
            nums.append(n)
            stamps.append(rows[0]["monotonic_ns"])
        require(
            batches == report["batches"] == terminal["batches_sent"]
            and len(nums) * 3 == terminal["samples_sent"] == report["samples"],
            "count mismatch",
        )
        require(
            nums
            and stamps[0]
            <= events[0]["monotonic_ns"]
            < events[1]["monotonic_ns"]
            <= stamps[-1]
            and all(a < b for a, b in pairwise(stamps))
            and all(a < b for a, b in pairwise(nums)),
            "missing endpoint or out of order",
        )
        return nums

    def energy(self, nums, start, end):
        first = bisect_right(self.times, start) - 1
        last = bisect_right(self.times, end)
        if first < 0 or last >= len(self.rows) or start >= end:
            return {"invalid": "coverage"}
        if (
            nums[0] > first + 1
            or nums[-1] < last + 1
            or nums[-1] - nums[0] + 1 != len(nums)
        ):
            return {"invalid": "sensor link"}
        return integrate(self.rows[first : last + 1], start, end)


def integrate(rows, start, end):
    """Treat each reported wattage as a preceding-interval mean. No channel sum."""
    if not rows or start >= end or rows[0]["t"] > start or rows[-1]["t"] < end:
        return {"invalid": "coverage"}
    totals = {k: [0.0, 0.0, 0.0] for k in ("cpu", "gpu")}
    full = 0
    for a, b in pairwise(rows):
        dt = b["t"] - a["t"]
        if not 40_000_000 <= dt <= 175_000_000:
            return {"invalid": "cadence"}
        if any(not -2_000_000 <= s["lag_ns"] <= 45_000_000 for s in (a, b)):
            return {"invalid": "delivery"}
        if any(s["battery_plugged"] is not True for s in (a, b)):
            return {"invalid": "unplugged"}
        overlap = min(end, b["t"]) - max(start, a["t"])
        if overlap <= 0:
            continue
        full += int(overlap == dt)
        for channel, triple in totals.items():
            power = b[channel + "_power"]
            if (
                not math.isfinite(power)
                or power < 0
                or (power == 0 and channel == "cpu")
            ):
                return {"invalid": "power"}
            triple[0] += power * overlap / NS
            triple[1] += power * dt / NS if overlap == dt else 0
            triple[2] += power * dt / NS
    if full < 10:
        return {"invalid": "resolution"}
    return {
        "full": full,
        "cpu_j": totals["cpu"],
        "gpu_j": totals["gpu"] if totals["gpu"][0] > 0 else None,
        "charging": any(r["battery_charging"] for r in rows),
        "cpu_c_end": rows[-1]["temp"]["cpu_temp_avg"],
        "gpu_c_end": rows[-1]["temp"]["gpu_temp_avg"],
        "median_gpu_active": median(r["gpu_active_ratio"] for r in rows),
    }


if __name__ == "__main__":
    import sys

    trace = Trace(sys.argv[1])
    ids = trace.verify("check", {"stage": "unscored"})
    print(len(ids), trace.energy(ids, *load(trace.root / "window.json")))

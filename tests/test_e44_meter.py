"""Pure checks for E44 interval arithmetic and the live replay integrity boundary."""

import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/e44"))
from audit import Trace, integrate, load


class Intervals(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {
                "t": i * 100_000_000,
                "lag_ns": 0,
                "battery_plugged": True,
                "cpu_power": 4.0,
                "gpu_power": 2.0,
                "battery_charging": False,
                "temp": {"cpu_temp_avg": 40.0, "gpu_temp_avg": 35.0},
                "gpu_active_ratio": 0.4,
            }
            for i in range(14)
        ]
        self.start, self.end = 50_000_000, 1_250_000_000

    def test_partial_edges_separate_channels(self):
        r = integrate(self.rows, self.start, self.end)
        for v, w in zip(r["cpu_j"], (4.8, 4.4, 5.2), strict=True):
            self.assertAlmostEqual(v, w)
        self.assertAlmostEqual(r["gpu_j"][0], 2.4)
        self.assertEqual(r["full"], 11)

    def test_bad_windows(self):
        self.assertEqual(
            integrate(self.rows, self.start, 500_000_000)["invalid"], "resolution"
        )
        self.assertEqual(integrate(self.rows, -1, self.end)["invalid"], "coverage")
        for key, value, why in (
            ("t", 700_000_000, "cadence"),
            ("lag_ns", 50_000_000, "delivery"),
            ("cpu_power", float("nan"), "power"),
            ("battery_plugged", False, "unplugged"),
        ):
            rows = [r.copy() for r in self.rows]
            rows[5][key] = value
            self.assertEqual(integrate(rows, self.start, self.end)["invalid"], why)

    @unittest.skipUnless(os.getenv("E44_TRACE"), "optional live meter rehearsal")
    def test_reject_modified_trace(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "run"
            shutil.copytree(os.environ["E44_TRACE"], root)
            trace = Trace(root)
            labels = {"stage": "unscored"}
            ids = trace.verify("check", labels)
            self.assertNotIn("invalid", trace.energy(ids, *load(root / "window.json")))
            with self.assertRaises(ValueError):
                trace.verify("check", {"stage": "wrong"})
            trace.rows[ids[0] - 1]["cpu_power"] += 1
            with self.assertRaisesRegex(ValueError, "power"):
                trace.verify("check", labels)
            file = root / "runs/check/mcp-capture-terminal.json"
            file.write_text(json.dumps({**load(file), "tail_complete": False}))
            with self.assertRaisesRegex(ValueError, "incomplete"):
                Trace(root).verify("check", labels)

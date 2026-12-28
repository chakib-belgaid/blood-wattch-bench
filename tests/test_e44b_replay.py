"""Synthetic fixtures only. A complete grid must survive portable replay unchanged."""

import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.e44b import deployment, plan, replay, report, trial

# isort: split
from meter import write
from test_e44b_trial import reply


class Reporting(unittest.TestCase):
    def test_strict_paired_rule(self):
        def three(*times):
            return [{"pass_s": t, "passed": True, "confirmed": True} for t in times]

        a = three(10, 10, 10)
        b = three(11, 11, 11)
        self.assertEqual(report.compare(a, b)["decision"], "unresolved")
        b = three(15, 13, 9)
        self.assertEqual(report.compare(a, b)["decision"], "unresolved")
        b = three(15, 13, 14)
        self.assertEqual(report.compare(a, b)["decision"], "A faster")
        self.assertEqual(report.compare(b, a)["decision"], "B faster")
        b[-1]["confirmed"] = False
        self.assertIn("challenge", report.compare(a, b)["decision"])
        b[-1]["passed"] = False
        self.assertEqual(report.compare(a, b)["decision"], "insufficient coverage")

    def test_source_digest_and_wrong_answer(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "challenge.json"
            write(
                f,
                {
                    "sha256": hashlib.sha256(b"fixture").hexdigest(),
                    "image": deployment.SPEC["image"],
                    "result": {"stage": "output", "status": 0, "output": "1\n"},
                },
            )
            self.assertTrue(replay.check_source(f, "fixture", "js", [], ["1"], False))
            self.assertFalse(replay.check_source(f, "fixture", "js", [], ["0"], False))
            with self.assertRaisesRegex(ValueError, "challenge input"):
                replay.check_source(f, "changed", "js", [], ["1"], False)

    def test_coverage(self):
        with self.assertRaisesRegex(ValueError, "missing"):
            report.tables([])
        duplicate = {"model": "qwen4", "seed": 4401, "task": "union", "lang": "blood"}
        with self.assertRaisesRegex(ValueError, "duplicate"):
            report.tables([duplicate, duplicate])

    def build(self, base, receipt):
        t = 0
        for seed, key in plan.groups():
            directory = base / f"{seed}-{key}"
            root = directory / "agent"
            (root / "cells").mkdir(parents=True)
            (directory / "verification").mkdir()
            (root / "server.log").write_text("intentionally excluded")
            for name in ("host", "meter"):
                write(root / (name + ".json"), {})
            write(root / "method.json", receipt)
            write(
                root / "start.json",
                {
                    "model": key,
                    "seed": seed,
                    "time": deployment.SPEC["not_before"].isoformat(),
                },
            )
            write(root / "schedule.json", plan.schedule(seed))
            write(root / "server.json", deployment.identity(key))
            write(
                root / "warm.json",
                [
                    {
                        "request": deployment.warm_request(key, i),
                        "reply": reply(key, "READY"),
                    }
                    for i in (100, 101)
                ],
            )
            for _, task, lang in plan.schedule(seed):
                t += 200_000_000_000
                name = f"{seed}-{key}-{task}-{lang}"
                capture = root / "runs" / name
                capture.mkdir(parents=True)
                write(capture / "mcp-capture-terminal.json", {"capture_id": name})
                end = t + 180_000_000_001
                write(
                    root / "cells" / (name + ".json"),
                    {
                        "labels": trial.labels(key, seed, task, lang),
                        "start": t,
                        "end": end,
                        "attempts": [
                            {
                                "issued": t + 1,
                                "received": end,
                                "end": end,
                                "request": deployment.request(
                                    key, trial.initial(task, lang), seed
                                ),
                                "judge": {"verdict": "generation_timeout"},
                            }
                        ],
                    },
                )

    def test_all_timeouts_round_trip_and_tamper(self):
        # The real MCP implementation has its own live trace tests. Here replace
        # only physical readings, never a request, trial, verdict or summary.
        with (
            tempfile.TemporaryDirectory() as tmp,
            contextlib.redirect_stdout(io.StringIO()),
            patch.object(replay, "Trace") as trace,
        ):
            root = Path(tmp)
            data = root / "fixture"
            receipt = {"sha256": "synthetic"}
            write(root / "host.json", {})
            write(root / "meter.json", {})
            self.build(data, receipt)
            trace.return_value.times = []
            trace.return_value.energy.return_value = {"invalid": "coverage"}
            with (
                patch.object(replay, "frozen", return_value=receipt),
                patch.object(replay, "RECEIPT", root / "method.json"),
            ):
                doc = replay.analyze(data, root / "first")
                self.assertEqual(doc["combined"]["trials"], 135)
                self.assertEqual(doc["combined"]["passes"], 0)
                self.assertEqual(doc["combined"]["energy_windows"], 0)
                self.assertEqual(doc["cells_below_minimum"], 45)
                self.assertGreater(doc["combined"]["failed_s"], 0)
                replay.transfer(data, root / "archive", True)
                replay.transfer(root / "archive", root / "copy", False)
                self.assertFalse(list((root / "copy").rglob("server.log")))
                replay.analyze(root / "copy", root / "second")
                for path in (root / "first").iterdir():
                    self.assertEqual(
                        path.read_bytes(), (root / "second" / path.name).read_bytes()
                    )
                files = sorted(data.rglob("mcp-capture-terminal.json"))
                files[1].write_bytes(files[0].read_bytes())
                with self.assertRaisesRegex(ValueError, "reused capture"):
                    replay.analyze(data, root / "invalid")
                manifest = next((root / "archive").rglob("agent.sha256.json"))
                hashes = json.loads(manifest.read_bytes())
                hashes["agent/warm.json"] = "x"
                manifest.write_text(json.dumps(hashes))
                with self.assertRaisesRegex(ValueError, "changed evidence"):
                    replay.transfer(root / "archive", root / "broken", False)

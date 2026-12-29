"""Exercise replay rejection with synthetic clocks and actual archived oracle data."""

import copy
import importlib.util
import json
import os
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.e44c import LAB, replay, worker_audit
from tools.e44c.workload import hashed, worker_plan

# isort: split
import runtime


class WorkerHistory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        oracle = worker_audit.archived_answers()
        cls.build = {"test_only": True}
        cls.cpus = {"worker": 2, "broker": 0}
        cls.cells = []
        start = 10
        for seed, case, lang in worker_plan():
            group = f"{seed}-{case}"
            answers = oracle[group]
            depth = 32 if case == "queue32" else 1
            rows = [
                [i, i // depth * 100, i // depth * 100 + 80, value]
                for i, value in enumerate(answers)
            ]
            cls.cells.append(
                {
                    "id": f"{group}-{lang}",
                    "start": start,
                    "rows": rows,
                    "correct": True,
                    "input_sha256": hashed(runtime.jobs(case, seed)),
                }
            )
            start += 10**8
        cls.raw = {
            "build": cls.build,
            "cpu": cls.cpus,
            "cells": cls.cells,
            "reference": oracle,
        }
        spec = importlib.util.spec_from_file_location("e44c_worker_run", LAB / "run.py")
        cls.runner = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.runner)

    def test_native_lab_record(self):
        target = {"boot_id": "boot", "kernel": "test", "target": "2" * 64}
        spec = tomllib.loads((LAB / "experiment.toml").read_text())
        index = {
            "experiment": LAB.name,
            "spec": spec,
            "params": spec["params"],
            "system": target,
            "repeats": [{"returncode": 0}],
            "finished": True,
        }
        summary = {"manifest_sha256": target["target"], "trials": 102, "mismatches": []}
        replay.check_lab(index, summary, spec, target)
        for update in (
            {"aborted": "thermal"},
            {"system": dict(target, boot_id="changed")},
            {"params": {}},
            {"repeats": [{"returncode": 1}]},
        ):
            with self.assertRaises(ValueError):
                replay.check_lab({**index, **update}, summary, spec, target)
        with self.assertRaises(ValueError):
            replay.check_lab(index, dict(summary, mismatches=["bad"]), spec, target)

    def test_runner_seal_including_modified_binary(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d).resolve()
            spec = tomllib.loads((LAB / "experiment.toml").read_text())
            sample = base / "sample"
            sample.write_bytes(b"fixture")
            manifest = base / "manifest.json"
            manifest.write_text(json.dumps({"sample": self.runner.sha(sample)}))
            sha = self.runner.sha(manifest)
            (base / "sealed").write_text(sha)
            env = {"WATTCH_PARAMS": json.dumps(spec["params"]), "WATTCH_OUT": d}

            def container(cmd, stdout, check, timeout):
                self.assertEqual(
                    cmd[-3:], ["--bundle", base / "capture", "e44c-capture"]
                )
                self.assertTrue(check)
                self.assertGreater(timeout, 0)
                stdout.write(
                    json.dumps(
                        {
                            "cells": [
                                {"id": r["id"], "correct": True} for r in self.cells
                            ]
                        }
                    ).encode()
                )

            with (
                patch.dict(os.environ, env),
                patch.object(self.runner, "HERE", base),
                patch.object(self.runner, "BASE", base),
                patch.object(self.runner.sp, "run", side_effect=container) as call,
            ):
                self.runner.main()
                summary = json.loads((base / "summary.json").read_text())
                self.assertEqual(
                    summary, {"manifest_sha256": sha, "trials": 102, "mismatches": []}
                )
                sample.write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError, "changed input"):
                    self.runner.main()
                call.assert_called_once()

    def test_registered_counts_and_data(self):
        params = tomllib.loads((LAB / "experiment.toml").read_text())["params"]
        self.assertEqual(params["trials"], len(worker_plan()))
        self.assertEqual(
            self.runner.validate(self.raw, params["trials"])["mismatches"], []
        )
        rows = worker_audit.review(self.raw, self.build, self.cpus)
        with tempfile.TemporaryDirectory() as d:
            summary, pairs, queue = worker_audit.tables(rows, Path(d))
            self.assertEqual(len(summary), 34)
            self.assertEqual(len(queue), 12)
            self.assertTrue(all(p["decision"] == "unresolved" for p in pairs))
            self.assertTrue(
                all(
                    q["median_32_over_1"] == 1 for q in queue if q["metric"] == "p95_ms"
                )
            )

    def test_tampering(self):
        for key, bad in (
            ("id", "rerun"),
            ("input_sha256", "other"),
            ("correct", False),
            ("start", 0),
        ):
            data = dict(
                self.raw, cells=[dict(self.cells[0], **{key: bad}), *self.cells[1:]]
            )
            with self.assertRaises(ValueError):
                worker_audit.review(data, self.build, self.cpus)
        with self.assertRaises(ValueError):
            self.runner.validate(dict(self.raw, cells=self.cells[1:]), 102)
        with self.assertRaises(ValueError):
            worker_audit.review(dict(self.raw, reference={}), self.build, self.cpus)
        with self.assertRaises(ValueError):
            worker_audit.review(self.raw, {}, self.cpus)
        with self.assertRaises(ValueError):
            worker_audit.review(self.raw, self.build, {"broker": 2, "worker": 0})

    def test_queue_and_clock(self):
        index = next(i for i, row in enumerate(self.cells) if "queue32" in row["id"])
        for col, bad in ((0, 9), (1, 0), (2, -1), (3, -1)):
            cells = list(self.cells)
            cells[index] = copy.deepcopy(cells[index])
            cells[index]["rows"][32][col] = bad
            with self.assertRaises(ValueError):
                worker_audit.review(dict(self.raw, cells=cells), self.build, self.cpus)

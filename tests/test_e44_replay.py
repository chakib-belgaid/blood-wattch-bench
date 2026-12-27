"""Replay checks use synthetic data only. They start no compiler or model."""

import importlib.util
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/e44"))
import agent
from grader import grade
from tasks import oracle, suite

path = Path(__file__).resolve().parents[1] / "scripts/analyze-44-blood.py"
spec = importlib.util.spec_from_file_location("e44_replay", path)
replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)


class Replay(unittest.TestCase):
    def test_decision(self):
        for a, b, winner in [
            ([1, 1, 1], [1.11, 1.3, 1.2], "A faster"),
            ([1.2, 1.3, 1.1], [1, 1, 1], "B faster"),
            ([1, 1, 1], [1.1, 1.1, 1.1], "unresolved"),
            ([1, 1, 1], [2, 2, 0.8], "unresolved"),
        ]:
            self.assertEqual(replay.compare(a, b)["result"], winner)
        self.assertEqual(replay.nearest(list(range(20, 0, -1)), 0.95), 19)

    def test_reject_bad_jobs(self):
        expected = [7] * 4096
        rows = [[i, i * 20, i * 20 + 15, 7] for i in range(len(expected))]
        data = replay.validate_rows(rows, "queue1", 4401, expected)
        self.assertEqual(data["p95_ms"], 15 / 1e6)
        with self.assertRaises(ValueError):
            replay.validate_rows(rows, "queue32", 4401, expected)
        rows[1][1] = 10
        with self.assertRaises(ValueError):
            replay.validate_rows(rows, "queue1", 4401, expected)

    def test_recompute_answer_and_time(self):
        task = "backlog"
        cases = suite(task)
        result = {
            "stage": "output",
            "output": "\n".join(str(oracle(task, x)) for x in cases),
            "status": 0,
            "sandbox_ns": 0,
            "run_ns": 0,
            "build_ns": 0,
        }
        result["verdict"], result["feedback"] = grade(task, result, cases)
        response = {
            "model": agent.MODEL,
            "choices": [{"finish_reason": "stop", "message": {"content": "mock"}}],
            "timings": {"cache_n": 0, "prompt_n": 20, "predicted_n": 10},
            "usage": {"prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 30},
        }
        with (
            patch.object(agent, "generate", return_value=response),
            patch.object(agent, "evaluate", return_value=result),
        ):
            trial = agent.episode(None, None, 4401, task, "rust")
        self.assertTrue(replay.validate_trial(trial, 4401, task, "rust")["first_pass"])
        with self.assertRaises(ValueError):
            replay.validate_trial(trial, 4402, task, "rust")
        result["output"] = "0"
        with self.assertRaisesRegex(ValueError, "verdict"):
            replay.validate_trial(trial, 4401, task, "rust")

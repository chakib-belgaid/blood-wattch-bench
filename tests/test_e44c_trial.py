"""Bounded episodes, replay integrity and separation of infrastructure failures."""

import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from tests.test_e44b_trial import output
from tests.test_e44b_trial import reply as old_reply
from tools.e44c import controls, judge, plan, preflight, trial

# isort: split
from audit import load


def reply(key, text, reason="stop"):
    return {
        **old_reply(key, text, reason),
        "system_fingerprint": trial.llm.SPEC["build"],
    }


KEY = "qwen4"
TARGET = "4" * 64
ARGS = (TARGET, KEY, 4401, "backlog", "rattle")
SRC = controls.RATTLE["backlog"]


def simulated(answers, results, log=None):
    with (
        patch.object(trial.llm, "generate", side_effect=answers),
        patch.object(judge, "invoke", side_effect=results),
    ):
        return trial.episode(None, *ARGS, failed=log)


def correct():
    return dict(output("backlog"), isolation=dict(judge.ISOLATION))


class Trial(unittest.TestCase):
    def test_native_target_and_night(self):
        plan.night(plan.NOT_BEFORE)
        with self.assertRaisesRegex(ValueError, "agreed night"):
            plan.night(plan.NOT_BEFORE - timedelta(microseconds=1))
        target = {
            "target": TARGET,
            "system": "Linux",
            "arch": "x86_64",
            "avx2": True,
            "broker_core": [0, 0],
            "worker_core": [0, 2],
            "rattle_revision": plan.RATTLE_REVISION,
            "prepared_at": plan.NOT_BEFORE.isoformat(),
        }
        plan.validate_target(target, TARGET)
        for change in (
            {"arch": "arm64"},
            {"avx2": False},
            {"worker_core": [0, 0]},
            {"rattle_revision": "other"},
            {"target": "sha256:" + TARGET},
        ):
            with self.assertRaises(ValueError):
                plan.validate_target({**target, **change}, TARGET)

    def test_partial_and_repair(self):
        cell = simulated([reply(KEY, "fn", "length"), reply(KEY, SRC)], [correct()])
        row = trial.replay(cell, *ARGS)
        self.assertEqual(row["outcomes"], "length/pass")
        self.assertFalse(row["first_pass"])
        self.assertTrue(row["passed"])
        self.assertGreaterEqual(row["pass_s"], row["response_s"])
        self.assertEqual(row["pass_s"], row["spent_s"])
        self.assertEqual(row["completion_tokens"], 20)
        cell["attempts"][1]["request"]["messages"][2]["content"] = "unearned hint"
        with self.assertRaisesRegex(ValueError, "prompt"):
            trial.replay(cell, *ARGS)

    def test_changed_evidence(self):
        for field, value in (
            ("submitted_sha256", "x"),
            ("isolation", {}),
            ("target", "b" * 64),
            ("source", "fn solve"),
            ("sandbox_ns", 10**17),
            ("feedback", "changed"),
            ("verdict", "public"),
            ("output", ""),
        ):
            with self.subTest(field=field):
                cell = simulated([reply(KEY, SRC)], [correct()])
                self.assertTrue(trial.replay(cell, *ARGS)["first_pass"])
                cell["attempts"][0]["judge"][field] = value
                with self.assertRaises(ValueError):
                    trial.replay(cell, *ARGS)

    def test_failures_have_cost_and_no_completion(self):
        for replies in (
            [TimeoutError()],
            [reply(KEY, "", "length")] * 3,
            [reply(KEY, "")] * 3,
        ):
            cell = simulated(replies, [])
            row = trial.replay(cell, *ARGS)
            self.assertFalse(row["passed"])
            self.assertIsNone(row["pass_s"])
            self.assertIsNone(row["response_s"])
            self.assertGreater(row["spent_s"], 0)

    def test_late_answer_has_no_pass_time(self):
        cell = simulated([reply(KEY, SRC)], [correct()])
        cell["end"] = cell["attempts"][0]["end"] = (
            cell["start"] + trial.llm.CFG["trial_timeout_s"] * trial.NS + 1
        )
        self.assertIsNone(trial.replay(cell, *ARGS)["pass_s"])

    def test_infrastructure_fault_does_not_count_as_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "infra.json"
            with self.assertRaises(RuntimeError):
                simulated([reply(KEY, SRC)], [RuntimeError("judge unavailable")], log)
            self.assertEqual(load(log)["fault"], "RuntimeError")
            self.assertNotIn("judge", load(log)["attempts"][0])

    def test_challenge_binds_source_target_and_cases(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "checked.json"
            args = (TARGET, SRC, "rattle", "backlog", path)
            cases = trial.challenge.challenge("backlog")
            extra = "\n".join(
                str(trial.challenge.alternate("backlog", x)) for x in cases
            )
            with patch.object(
                judge, "invoke", return_value=dict(correct(), output=extra)
            ):
                self.assertTrue(trial.independent(*args, execute=True))
            self.assertTrue(trial.independent(*args))
            with self.assertRaisesRegex(ValueError, "identity"):
                trial.independent(TARGET, SRC + " ", *args[2:])
            doc = load(path)
            doc["result"]["output"] += "4"
            path.write_text(json.dumps(doc))
            self.assertFalse(trial.independent(*args))

    def test_admission_and_control_coverage(self):
        rows = [
            {"id": "exp44b", "status": "done"},
            {"id": "exp44c", "status": "running", "depends_on": ["exp44b"]},
            {"id": "exp44d", "status": "proposed"},
        ]
        plan.admission(rows)
        rows[-1]["status"] = "running"
        with self.assertRaises(ValueError):
            plan.admission(rows)
        with self.assertRaises(ValueError):
            preflight.validate({}, TARGET)


if __name__ == "__main__":
    unittest.main()

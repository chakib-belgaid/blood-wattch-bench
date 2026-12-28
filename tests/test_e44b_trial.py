"""Verify the executed request path, timing boundaries, and night admission."""

import copy
import itertools
import json
import os
import tarfile
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from tools.e44b import ROOT, deployment, plan, source, trial
from tools.e44b.deployment import MODELS, ORDER, SPEC

# isort: split
# The E44b package initializes the frozen E44 import path.
import agent
from audit import Trace
from meter import meter
from tasks import TASKS, oracle, suite


def reply(key, text, reason="stop"):
    return {
        "model": MODELS[key]["name"],
        "system_fingerprint": SPEC["build"],
        "choices": [
            {"finish_reason": reason, "message": {"role": "assistant", "content": text}}
        ],
        "timings": {"cache_n": 0, "prompt_n": 23, "predicted_n": 10},
        "usage": {"prompt_tokens": 23, "completion_tokens": 10, "total_tokens": 33},
    }


def output(task):
    return {
        "build_ns": 0,
        "run_ns": 0,
        "stage": "output",
        "status": 0,
        "output": "\n".join(str(oracle(task, x)) for x in suite(task)),
    }


def simulated(key, responses, answers):
    with (
        patch.object(trial, "generate", side_effect=responses),
        patch.object(source, "sandbox", side_effect=answers),
    ):
        result = trial.episode(None, SPEC["image"], key, 4401, "backlog", "blood")
    return {"labels": trial.labels(key, 4401, "backlog", "blood"), **result}


def check(cell, key="qwen4"):
    return trial.replay(cell, key, 4401, "backlog", "blood")


class Trial(unittest.TestCase):
    def test_schedule(self):
        groups = list(plan.groups())
        for i in range(3):
            self.assertEqual({key for _, key in groups[i::3]}, set(ORDER))
        cells = [(key, *case) for seed, key in groups for case in plan.schedule(seed)]
        self.assertEqual(len(cells), 135)
        self.assertEqual(
            set(cells),
            set(
                itertools.product(
                    ORDER, plan.PARAM["seeds"], TASKS, plan.PARAM["languages"]
                )
            ),
        )
        self.assertEqual([x[1:] for x in cells if x[0] == "qwen4"], list(agent.plan()))

    def test_launch_boundary(self):
        items = [
            {"id": "exp44", "status": "done"},
            {
                "id": "exp44b",
                "status": "running",
                "needs_lab": False,
                "depends_on": ["exp44"],
            },
        ]
        when = SPEC["not_before"]
        plan.admission(items, when)
        with self.assertRaisesRegex(ValueError, "night window"):
            plan.admission(items, when - timedelta(seconds=1))
        with self.assertRaises(ValueError):
            plan.admission([*items, {"id": "other", "status": "running"}], when)
        for k, v in (
            ("needs_lab", True),
            ("status", "blocked"),
            ("status", "ready"),
            ("depends_on", []),
        ):
            changed = copy.deepcopy(items)
            changed[1][k] = v
            with self.assertRaises(ValueError):
                plan.admission(changed, when)

    def test_qwen_unchanged(self):
        messages = trial.initial("union", "js")
        self.assertEqual(
            deployment.request("qwen4", messages, 4402), agent.request(messages, 4402)
        )
        self.assertEqual(MODELS["qwen4"]["sha256"], agent.CFG["sha256"])
        for key in ORDER:
            body = deployment.request(key, messages, 4402)
            for k, v in agent.CFG["sampling"].items():
                self.assertEqual(body[k], v)
            self.assertEqual(body["messages"], messages)
            self.assertEqual(body["seed"], 4402)

    def test_repair_clocks_and_integrity(self):
        bad = reply("qwen4", "```blood\nbroken\n```")
        good = reply("qwen4", "```priv fn solve(xs: Vec<u64>) -> u64 {\n0\n}\n```")
        failure = {
            "build_ns": 0,
            "run_ns": 0,
            "stage": "build",
            "status": 1,
            "diagnostic": "broken",
        }
        cell = simulated("qwen4", [bad, good], [failure, output("backlog")])
        first, last = cell["attempts"]
        row = check(cell)
        self.assertTrue(row["passed"])
        self.assertFalse(row["first_pass"])
        self.assertIn("broken", last["request"]["messages"][-1]["content"])
        self.assertEqual(row["response_s"], (last["received"] - cell["start"]) / 1e9)
        self.assertEqual(row["pass_s"], (last["end"] - cell["start"]) / 1e9)
        self.assertLess(first["end"], last["received"])
        self.assertLess(row["response_s"], row["pass_s"])
        self.assertTrue(last["judge"]["source"].startswith("priv fn solve"))
        for section, k, v in (
            ("judge", "source", "0"),
            ("judge", "feedback", "wrong"),
            ("judge", "output", "1"),
            ("judge", "build_ns", -1),
            ("request", "seed", 4401),
            ("request", "cache_prompt", True),
        ):
            corrupt = copy.deepcopy(cell)
            corrupt["attempts"][-1][section][k] = v
            with self.assertRaises(ValueError):
                check(corrupt)
        with self.assertRaises(ValueError):
            check(cell, "inkling")

    def test_length_empty_timeout_refusal_and_reasoning(self):
        key = "glimmer"
        partial = reply(key, None, "length")
        partial["choices"][0]["message"]["reasoning_content"] = "unsubmitted"
        refuse = reply(key, None)
        refuse["choices"][0]["message"]["refusal"] = "refused"
        empty = reply(key, "")
        cell = simulated(key, [partial, refuse, empty], [])
        row = check(cell, key)
        self.assertEqual(row["outcomes"], "length/refusal/format")
        self.assertIsNone(row["pass_s"])
        self.assertIsNone(row["response_s"])
        self.assertGreater(row["spent_s"], 0)
        self.assertNotIn("unsubmitted", str(cell["attempts"][-1]["request"]))
        cell = simulated(key, [TimeoutError()], [])
        self.assertEqual(check(cell, key)["outcomes"], "generation_timeout")
        self.assertIsNone(check(cell, key)["completion_tokens"])

    def test_bad_reply(self):
        for k, v in (("model", "other"), ("system_fingerprint", "changed")):
            r = reply("qwen4", "abc")
            r[k] = v
            with self.assertRaises(ValueError):
                deployment.check_reply("qwen4", r)
        for section, k in (("timings", "cache_n"), ("usage", "completion_tokens")):
            r = reply("inkling", "abc")
            r[section][k] = 1
            with self.assertRaises(ValueError):
                deployment.check_reply("inkling", r)

    @unittest.skipUnless(os.getenv("E44B_DOCKER"), "needs the pinned sandbox image")
    def test_frozen_first_reply_stops_the_live_loop(self):
        with tarfile.open(ROOT / "results/e44/evidence/agent.tar.gz") as archive:
            for seed in (4401, 4402):
                previous = json.load(
                    archive.extractfile(f"agent/cells/{seed}-backlog-blood.json")
                )
                args = ("qwen4", seed, "backlog", "blood")
                with patch.object(
                    trial, "generate", side_effect=[previous["attempts"][0]["reply"]]
                ) as gen:
                    run = trial.episode(None, SPEC["image"], *args)
                gen.assert_called_once()
                self.assertEqual(
                    run["attempts"][0]["request"], previous["attempts"][0]["request"]
                )
                row = trial.replay({"labels": trial.labels(*args), **run}, *args)
                self.assertTrue(row["first_pass"])

    @unittest.skipUnless(
        os.getenv("E44B_MCP") and os.getenv("E44B_DOCKER"), "unscored live control"
    )
    def test_isolated_judging_inside_real_capture(self):
        args = ("qwen4", 4401, "backlog", "blood")
        name = "check-4401-qwen4-backlog-blood"
        tags = {**trial.labels(*args), "stage": "unscored"}
        with tarfile.open(ROOT / "results/e44/evidence/agent.tar.gz") as archive:
            cell = json.load(archive.extractfile("agent/cells/4401-backlog-blood.json"))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with (
                meter(root) as m,
                patch.object(
                    trial, "generate", side_effect=[cell["attempts"][0]["reply"]]
                ),
                m.capture(name, tags),
            ):
                run = trial.episode(None, SPEC["image"], *args)
            trace = Trace(root)
            ids = trace.verify(name, tags)
            self.assertTrue(ids)
            self.assertEqual(len(run["attempts"]), 1)
            self.assertEqual(run["attempts"][0]["judge"]["verdict"], "pass")
            self.assertEqual(
                run["attempts"][0]["judge"]["source"],
                cell["attempts"][2]["reply"]["choices"][0]["message"][
                    "content"
                ].strip(),
            )
            self.assertNotIn("invalid", trace.energy(ids, run["start"], run["end"]))

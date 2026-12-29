"""Input, isolation, source and ordering invariants for the six-language study."""

import itertools
import json
import subprocess as sp
import unittest
from unittest.mock import patch

from tools.e44c import controls, judge, workload
from tools.e44c.compile_rattle import build_command

# isort: split
# The E44c package initializes the frozen E44 import path.
import runtime
from tasks import TASKS, prompt, suite


class Plan(unittest.TestCase):
    def test_planned_sets(self):
        plan = workload.agent_plan()
        self.assertEqual(len(plan), 216)
        self.assertEqual(
            set(plan),
            set(
                itertools.product(
                    workload.SEEDS,
                    ("qwen4", "glimmer", "inkling", "thinkingless"),
                    TASKS,
                    workload.LANGUAGES,
                )
            ),
        )
        workers = workload.worker_plan()
        self.assertEqual(len(workers), 102)
        old = [row for row in workers if row[-1] != "rattle"]
        self.assertEqual(sorted(old), sorted(runtime.schedule()))
        self.assertEqual(
            [(s, t) for s, t, l in workers if l == "rattle"],
            [(s, t) for s, t, l in workers if l == "blood"],
        )
        for seed in workload.SEEDS:
            orders = [
                [(t, l) for s, m, t, l in plan if s == seed and m == k]
                for k in ("qwen4", "glimmer", "inkling", "thinkingless")
            ]
            self.assertEqual(orders[1:], orders[:-1])
        for task in TASKS:
            first = [
                next(l for t, l in workload.order(seed, agent=True) if t == task)
                for seed in workload.SEEDS
            ]
            self.assertEqual(len(set(first)), 3)

    def test_existing_prompts_unchanged(self):
        for task in TASKS:
            for lang in runtime.LANGS:
                self.assertEqual(workload.question(task, lang), prompt(task, lang))
            rt = workload.question(task, "rattle")
            self.assertIn("function in Rattle.", rt)
            self.assertIn(TASKS[task], rt)
            self.assertEqual(
                rt.split("Syntax reference:")[0].replace("in Rattle.", "in Rust."),
                prompt(task, "rust").split("Syntax reference:")[0],
            )
            self.assertIn("--unproved", rt)
            self.assertNotIn(controls.RATTLE[task], rt)

    def test_compiler_boundary(self):
        for worker in (True, False):
            cmd = build_command("main.rt", "solution", worker=worker)
            self.assertTrue({"build", "--unproved"} <= set(cmd))
            self.assertEqual("-O3" in cmd, worker)
            self.assertEqual("--whole-program" in cmd, worker)
            self.assertNotIn("verdict", cmd)
        code = judge.program()
        self.assertIn("--unproved", code)
        compile(code, "judge", "exec")
        for task in TASKS:
            data = judge.payload("rattle", controls.RATTLE[task], suite(task))
            self.assertEqual(set(data), {"language", "source", "stdin"})
            self.assertIn(controls.RATTLE[task], data["source"])
            self.assertNotIn("dialect(Rust)", data["source"])
            self.assertEqual(len(data["stdin"].splitlines()), 200)

    def test_preserve_declarations(self):
        fence = chr(96) * 3
        for tag in ("rattle", "rt", "RT", "Rattle", "", "text"):
            for src in (
                "fn\nsolve(xs: &[u64]) -> u64 {0}",
                "priv fn solve(){}",
                "uint64_t\nsolve() {}",
            ):
                self.assertEqual(workload.extract(f"{fence}{tag}\n{src}\n{fence}"), src)
                self.assertEqual(workload.extract(f"{fence}{src}\n{fence}"), src)
        self.assertIsNone(workload.extract(f"{fence}rt\nfn a(){fence}" * 2))
        self.assertIsNone(workload.extract(f"{fence}rt\nfn a()\0{fence}"))
        self.assertIsNone(workload.extract("x" * 16385))

    def test_payload_never_enters_argv(self):
        payload = {
            "language": "python",
            "source": "# unique_source_marker",
            "stdin": "0\n",
        }
        for ident in ("a" * 64, "sha256:" + "1" * 64):
            expected = {"isolation": judge.ISOLATION}
            reply = sp.CompletedProcess([], 0, json.dumps(expected).encode(), b"")
            with patch.object(judge.sp, "run", return_value=reply) as call:
                self.assertEqual(judge.invoke(ident, payload), expected)
                args = call.call_args.args[0]
                self.assertNotIn("unique_source_marker", " ".join(args))
                self.assertEqual(json.loads(call.call_args.kwargs["input"]), payload)
                if ident.startswith("sha"):
                    self.assertIn("--network=none", args)
                    self.assertIn("--read-only", args)
                    self.assertNotIn("-v", args)
                else:
                    self.assertIn("StrictHostKeyChecking=yes", args)
                    self.assertIn("/mnt/e44c/judge-once", args)
        with self.assertRaises(ValueError):
            judge.invoke("latest", payload)

    def test_control_failure_never_charged_to_model(self):
        reply = sp.CompletedProcess([], 19, b"", b"unavailable")
        with (
            patch.object(judge.sp, "run", return_value=reply),
            self.assertRaises(RuntimeError),
        ):
            judge.evaluate("c" * 64, "rattle", "backlog", controls.RATTLE["backlog"])
        with (
            patch.object(judge.sp, "run", side_effect=sp.TimeoutExpired("ssh", 45)),
            self.assertRaises(sp.TimeoutExpired),
        ):
            judge.evaluate("c" * 64, "rattle", "backlog", controls.RATTLE["backlog"])
        reply = sp.CompletedProcess(
            [], 0, json.dumps({"isolation": {"uid": 0}}).encode(), b""
        )
        with (
            patch.object(judge.sp, "run", return_value=reply),
            self.assertRaises(ValueError),
        ):
            judge.invoke("b" * 64, {})


if __name__ == "__main__":
    unittest.main()

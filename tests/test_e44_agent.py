"""Deterministic agent controls. Only explicitly opted-in tests start Docker."""

import importlib.util
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/e44"))
import agent
from grader import evaluate, extract, grade, image_id
from tasks import PUBLIC, TASKS, oracle, prompt, suite

CORRECT = {
    "blood": """priv fn solve(xs: Vec<u64>) -> u64 {
    let q: u64 = 0
    let total: u64 = 0
    let i: u64 = 0
    while i < xs.len() {
        q += xs[i]
        q -= std.num.min(q, xs[i + 1])
        q = std.num.min(q, 17)
        total += q
        i += 2
    }
    total
}""",
    "cpp": """uint64_t solve(const vector<uint64_t>& xs) {
    uint64_t q=0, total=0;
    for (size_t i=0;i<xs.size();i+=2) {
        q+=xs[i];
        q=min<uint64_t>(17,q-min(q,xs[i+1]));
        total+=q;
    }
    return total;
}""",
    "rust": """fn solve(xs: &[u64]) -> u64 {
    let (mut q,mut total)=(0u64,0u64);
    for a in xs.chunks_exact(2) {
        q=(q+a[0]).saturating_sub(a[1]).min(17);
        total+=q;
    }
    total
}""",
    "js": """function solve(xs) {
    let q=0, total=0;
    for(let i=0; i<xs.length; i+=2) {
        q=Math.min(17,Math.max(0,q+xs[i]-xs[i+1]));
        total+=q;
    }
    return total;
}""",
    "python": """def solve(xs):
    q = total = 0
    for i in range(0,len(xs),2):
        q = min(17,max(0,q+xs[i]-xs[i+1]))
        total += q
    return total""",
}


spec = importlib.util.spec_from_file_location(
    "e44_verify", Path(__file__).resolve().parents[1] / "scripts/verify-44-blood.py"
)
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
alternate = verify.alternate


def response(code):
    return {
        "model": agent.MODEL,
        "choices": [{"finish_reason": "stop", "message": {"content": code}}],
        "usage": {"prompt_tokens": 15, "completion_tokens": 9, "total_tokens": 24},
        "timings": {"cache_n": 0, "prompt_n": 15, "predicted_n": 9},
    }


class Agent(unittest.TestCase):
    def test_disjoint_challenge(self):
        for task in TASKS:
            cases = verify.challenge(task)
            self.assertEqual(len(set(map(tuple, cases))), 1000)
            self.assertFalse(set(map(tuple, cases)) & set(map(tuple, suite(task))))
            self.assertTrue(all(oracle(task, x) == alternate(task, x) for x in cases))

    def test_judges(self):
        for task in TASKS:
            cases = suite(task)
            self.assertEqual(len(cases), 200)
            self.assertEqual(cases[:4], PUBLIC[task])
            expected = [str(alternate(task, xs)) for xs in cases]
            self.assertEqual([str(oracle(task, xs)) for xs in cases], expected)

            def verdict(answers, task=task, cases=cases):
                return grade(
                    task,
                    {"stage": "output", "status": 0, "output": "\n".join(answers)},
                    cases,
                )

            self.assertEqual(verdict(expected)[0], "pass")
            self.assertEqual(verdict(["0"] * 200)[0], "public")
            self.assertEqual(
                verdict(expected[:4]),
                ("hidden", "An additional correctness test failed."),
            )
            self.assertEqual(verdict([*expected, "42"])[0], "output")

    def test_plan_and_extract(self):
        schedule = list(agent.plan())
        self.assertEqual(len(schedule), 45)
        self.assertEqual(len(set(schedule)), 45)
        self.assertEqual(extract("```blood\nabc\n```"), "abc")
        self.assertIsNone(extract("```js\na\n```\n```js\nb\n```"))
        self.assertIsNone(extract("a" * 16385))
        self.assertIsNone(extract(""))
        for _, task, lang in schedule:
            self.assertIn(TASKS[task], prompt(task, lang))

    def test_bad_cache_and_usage(self):
        r = response("x")
        agent.check_reply(r)
        r["timings"]["cache_n"] = 3
        with self.assertRaises(ValueError):
            agent.check_reply(r)
        r["timings"]["cache_n"] = 0
        r["usage"]["completion_tokens"] = 2000
        with self.assertRaises(ValueError):
            agent.check_reply(r)

    def test_bounded_repairs(self):
        bad = {"verdict": "compile", "feedback": "test compiler"}
        for verdicts, attempts in [
            ([bad, bad, bad], 3),
            ([bad, {"verdict": "pass"}], 2),
        ]:
            with (
                patch.object(agent, "generate", return_value=response("code")),
                patch.object(agent, "evaluate", side_effect=verdicts),
            ):
                run = agent.episode(None, None, 4401, "backlog", "cpp")
            self.assertEqual(len(run["attempts"]), attempts)
            first, second = run["attempts"][:2]
            self.assertEqual(len(first["request"]["messages"]), 1)
            self.assertIn("test compiler", second["request"]["messages"][-1]["content"])
            self.assertEqual(first["request"]["seed"], 4401)
            self.assertEqual(second["request"]["seed"], 14401)
            self.assertEqual(run["end"], run["attempts"][-1]["end"])

    @unittest.skipUnless(
        os.getenv("E44_DOCKER"), "requires local isolated compiler image"
    )
    def test_sandbox_controls(self):
        image = image_id()
        for lang, src in CORRECT.items():
            with self.subTest(lang=lang):
                r = evaluate(image, lang, "backlog", src)
                self.assertEqual(r["verdict"], "pass", str(r)[:500])
                self.assertEqual(
                    evaluate(image, lang, "backlog", src.replace("17", "14"))[
                        "verdict"
                    ],
                    "public",
                )
        self.assertEqual(
            evaluate(image, "cpp", "backlog", "void broken(")["verdict"], "compile"
        )
        self.assertEqual(
            evaluate(image, "python", "backlog", "def solve(xs): raise ValueError")[
                "verdict"
            ],
            "execution",
        )
        self.assertEqual(
            evaluate(image, "python", "backlog", "def solve(xs):\n while True: pass")[
                "status"
            ],
            "timeout",
        )
        # A candidate sees only loopback up, an unprivileged user and read-only root.
        probe = """def solve(xs):
    import os
    import socket
    assert os.getuid() == 65534
    up = {n for _, n in socket.if_nameindex() if int(open('/sys/class/net/' + n + '/flags').read(),16) & 1}
    assert up == {'lo'}
    assert len(open('/proc/net/route').read().splitlines()) == 1
    assert os.statvfs('/').f_flag & os.ST_RDONLY
    assert 'CapEff:\\t0000000000000000' in open('/proc/self/status').read()
    return 0"""
        self.assertEqual(
            evaluate(image, "python", "backlog", probe)["verdict"], "public"
        )

"""Check the plan and all five trusted worker implementations."""

import collections
import itertools
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/e44"))
from runtime import CASES, LANGS, PARAM, answers, dispatch, jobs, schedule, worker


def reference(kind, x, n):
    values = []
    for _ in range(n):
        x = (1664525 * x + 1013904223) % 2**32
        values.append(x)
    if kind == "bins":
        return sum(
            f**2 for f in collections.Counter(x // 2**24 for x in values).values()
        )
    q = score = 0
    for v in values:
        q = min(127, max(0, q + v // 2**28 - 7 - v // 2**20 % 2))
        score += q
    return score


class Plan(unittest.TestCase):
    def test_schedule(self):
        plan = list(schedule())
        self.assertEqual(len(plan), 84)
        self.assertEqual(len(plan), len(set(plan)))
        for s in PARAM["seeds"]:
            self.assertEqual(jobs("queue1", s), jobs("queue32", s))
            self.assertEqual(len({j[-1] for j in jobs("queue32", s)}), 2)
            for c in CASES:
                self.assertEqual(
                    sum(r[3] for r in jobs(c, s)),
                    PARAM["long_events" if c.startswith("long-") else "events"],
                )
                expected = set(LANGS) - ({"python"} if c.startswith("long-") else set())
                self.assertEqual(
                    {lang for seed, case, lang in plan if (seed, case) == (s, c)},
                    expected,
                )

    @unittest.skipUnless(os.getenv("E44_BIN"), "compile trusted workers first")
    def test_real_workers_and_fifo(self):
        suite = [
            (i, k, s, n)
            for i, (k, s, n) in enumerate(
                itertools.product(
                    ("backlog", "bins"),
                    (0, 1, 2**32 - 1, 2**31, 4401),
                    (0, 1, 3, 150, 16384),
                )
            )
        ]
        expected = [reference(k, s, n) for _, k, s, n in suite]
        for lang in [*LANGS, "oracle"]:
            with (
                self.subTest(lang=lang),
                worker(Path(os.environ["E44_BIN"]), lang) as proc,
            ):
                for depth in (1, 32):
                    _, rows = dispatch(proc, suite, depth)
                    self.assertEqual(expected, answers(rows))
                    self.assertTrue(all(0 <= a < b for _, a, b, _ in rows))
                    self.assertTrue(
                        all(
                            r[1] >= prev[2]
                            for r, prev in zip(rows[depth:], rows[:-depth], strict=True)
                        )
                    )
                    if depth > 1:
                        self.assertLess(rows[depth - 1][1], rows[0][2])

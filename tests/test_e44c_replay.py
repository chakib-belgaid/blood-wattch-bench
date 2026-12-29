"""Do not promote partial cases or a failed challenge to a timing claim."""

import tempfile
import unittest
from pathlib import Path

from tools.e44c import report, workload


def example(*, changes=None):
    rows = []
    for seed, model, task, lang in workload.agent_plan():
        spent = 1 if lang == "blood" else 2
        row = {
            "seed": seed,
            "model": model,
            "task": task,
            "lang": lang,
            "id": f"{seed}-{model}-{task}-{lang}",
            "spent_s": spent,
            "first_pass": True,
            "passed": True,
            "confirmed": True,
            "attempts": 1,
            "outcomes": "pass",
            "empty_at_limit": 0,
            "completion_tokens": 31,
            "pass_s": spent,
            "response_s": spent - 0.25,
            "verdict_wait_s": 0.25,
        }
        if changes:
            row.update(changes.get((seed, model, task, lang), {}))
        rows.append(row)
    return rows


KEY = (4402, "qwen4", "backlog", "blood")
FAIL = {
    "passed": False,
    "first_pass": False,
    "confirmed": False,
    "pass_s": None,
    "response_s": None,
    "verdict_wait_s": None,
}


def verdict(rows):
    return next(
        p["decision"]
        for p in report.tables(rows)[1]
        if (p["task"], p["model"], p["A"], p["B"])
        == ("backlog", "qwen4", "blood", "rattle")
    )


class Report(unittest.TestCase):
    def test_adapter_table_counts_both_directions(self):
        rows = example(
            changes={
                (4401, "inkling", "backlog", "blood"): FAIL,
                (4402, "thinkingless", "retry", "rattle"): FAIL,
            }
        )
        pairs = report.adapter_pairs(rows)
        self.assertEqual(len(pairs), 54)
        outcomes = [r["confirmed"] for r in pairs]
        self.assertEqual(outcomes.count("both"), 52)
        self.assertEqual(outcomes.count("adapter only"), 1)
        self.assertEqual(outcomes.count("base only"), 1)
        for p in pairs:
            if p["confirmed"] == "base only":
                self.assertIsNone(p["thinkingless_pass_s"])

    def test_incomplete_pairs_and_spend(self):
        rows = example(changes={KEY: FAIL})
        self.assertEqual(verdict(rows), "insufficient coverage")
        r = report.summary([row for row in rows if not row["passed"]])
        self.assertIsNone(r["pass_s_median"])
        self.assertEqual((r["failed_s"], r["all_s"], r["passes"]), (1, 1, 0))
        self.assertEqual(
            verdict(example(changes={KEY: {"confirmed": False}})),
            "failed independent challenge",
        )

    def test_direction_rule(self):
        self.assertEqual(verdict(example()), "A faster")
        flip = {"pass_s": 3, "spent_s": 3, "response_s": 2.75}
        self.assertEqual(verdict(example(changes={KEY: flip})), "unresolved")
        ties = {
            (s, *KEY[1:]): {"pass_s": 1.875, "spent_s": 1.875, "response_s": 1.625}
            for s in workload.SEEDS
        }
        self.assertEqual(verdict(example(changes=ties)), "unresolved")

    def test_duplicates_and_invented_times_fail(self):
        for rows in (
            example()[:-1],
            example() + example()[:1],
            example(changes={KEY: dict(FAIL, pass_s=1)}),
        ):
            with self.assertRaises(ValueError):
                report.tables(rows)

    def test_render(self):
        rows = example(changes={KEY: FAIL, (4401, *KEY[1:]): FAIL})
        details = [
            {"id": r["id"], "verdict": "pass" if r["passed"] else "length"}
            for r in rows
        ]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            result = report.render(rows, details, out, "test")
            self.assertEqual(
                (result["confirmed"], result["scope"]), (214, "case studies")
            )
            self.assertEqual(
                result["blood_vs_rattle"], {"A faster": 11, "insufficient coverage": 1}
            )
            self.assertEqual(
                (
                    len((out / "cells.csv").read_text().splitlines()),
                    len((out / "model-language.csv").read_text().splitlines()),
                ),
                (73, 25),
            )
            self.assertEqual(result["incomplete_groups"], 1)

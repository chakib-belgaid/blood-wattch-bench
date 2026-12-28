"""Verify the public summary against the trial rows and archived submissions."""

import csv
import json
import subprocess
import sys
import tarfile
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/e44b"
MODELS = {
    "qwen4": "Qwen4-35B-A3B",
    "glimmer": "Muse Glimmer 1.5 30B",
    "inkling": "Inkling 2 Mini",
}


def rows(file):
    with file.open(newline="") as f:
        return list(csv.DictReader(f))


def passed_keys(group):
    return {
        (r["seed"], r.get("task", r.get("case")), r["lang"])
        for r in group
        if r["confirmed" if "confirmed" in r else "passed"] == "True"
    }


def interval_attempts(model):
    with tarfile.open(OUT / "evidence" / f"4401-{model}" / "agent.tar.gz") as archive:
        data = archive.extractfile(f"agent/cells/4401-{model}-union-blood.json").read()
    return [a["judge"] for a in json.loads(data)["attempts"]]


class Results(unittest.TestCase):
    def test_time_after_first_empty_length_stop(self):
        # A partial reply at the cap is not empty. Count from the next
        # attempt in 4401-inkling-union-blood, and only once per trial.
        report = (OUT / "retries.md").read_text()
        self.assertIn("| backlog | 1 | 1 | 1 | 76.80 |", report)
        self.assertIn("| union | 1 | 1 | 1 | 64.69 |", report)
        self.assertIn("| retry | 15 | 30 | 0 | 3190.67 |", report)
        self.assertIn("55 minutes and 32 seconds", report)

    def test_summary(self):
        readme = (ROOT / "README.md").read_text()
        trials = rows(OUT / "analysis/trials.csv")
        self.assertEqual(len(trials), 135)
        for key, model in MODELS.items():
            subset = [r for r in trials if r["model"] == key]
            if key == "qwen4":
                pilot = rows(ROOT / "results/e44/analysis/agent.csv")
                self.assertEqual(passed_keys(pilot), passed_keys(subset))
            first = sum(r["first_pass"] == "True" for r in subset)
            blood = [r for r in subset if r["lang"] == "blood"]
            queue = [r for r in blood if r["task"] == "backlog"]
            clocks = [
                median(float(r[k]) for r in queue) for k in ("response_s", "pass_s")
            ]
            self.assertIn(
                f"| {model} | {first}/{len(subset)} | {len(passed_keys(subset))}/{len(subset)} | "
                f"{len(passed_keys(blood))}/{len(blood)} | {clocks[0]:.2f} s | {clocks[1]:.2f} s |",
                readme,
            )
        for task, count in zip(
            ("backlog", "union", "retry"), (45, 42, 18), strict=True
        ):
            group = [r for r in trials if r["task"] == task]
            self.assertEqual(sum(r["confirmed"] == "True" for r in group), count)

    def test_interval_example(self):
        a, b, c = interval_attempts("qwen4")
        self.assertEqual([r["verdict"] for r in (a, b, c)], ["compile"] * 3)
        self.assertIn("let t: u64", a["source"])
        self.assertIn("covered[t as usize]", a["source"])
        self.assertIn(".to_u64()", a["feedback"])
        self.assertIn("covered[t.to_u64()]", b["source"])
        self.assertIn("no method", b["feedback"])
        self.assertEqual(a["source"], c["source"])
        (glimmer,) = interval_attempts("glimmer")
        self.assertIn("seen[t] = 1", glimmer["source"])
        self.assertEqual(glimmer["verdict"], "pass")

    def test_figures(self):
        with tempfile.TemporaryDirectory() as work:
            subprocess.run(
                [sys.executable, "-B", ROOT / "scripts/results_figures.py", work],
                check=True,
            )
            for name in ("timing.svg", "parser.svg", "outcomes.svg"):
                figure = (ROOT / "figures" / name).read_bytes()
                self.assertEqual(figure, (Path(work) / name).read_bytes())
                svg = ET.fromstring(figure)
                self.assertEqual(svg.attrib["role"], "img")
                self.assertTrue(svg.attrib["aria-label"])
                self.assertIn(f'src="figures/{name}"', (ROOT / "README.md").read_text())

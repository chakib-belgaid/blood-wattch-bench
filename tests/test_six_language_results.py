"""Check the public table and charts directly against the individual recordings."""

import csv
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "results/e44c/analysis"
LANGUAGES = {
    "blood": "Blood",
    "rattle": "Rattle, without proofs",
    "rust": "Rust",
    "cpp": "C++20",
    "python": "CPython",
    "js": "Node.js",
}


def rows(name):
    with (DATA / name).open(newline="") as src:
        return list(csv.DictReader(src))


def figure(name):
    return ET.parse(ROOT / f"figures/e44c-{name}.svg").getroot()


class PublicResults(unittest.TestCase):
    def test_readme(self):
        readme = (ROOT / "README.md").read_text()
        trials = rows("trials.csv")
        runtime = rows("runtime.csv")
        for lang, label in LANGUAGES.items():
            runs = [r for r in trials if r["lang"] == lang]
            self.assertEqual(len(runs), 36)
            first = sum(r["first_pass"] == "True" for r in runs)
            final = sum(r["confirmed"] == "True" for r in runs)
            times = []
            for case in ("backlog", "bins"):
                measurements = [
                    float(r["ms"])
                    for r in runtime
                    if r["lang"] == lang and r["case"] == case
                ]
                self.assertEqual(len(measurements), 3)
                times.append(f"{median(measurements):,.2f}")
            self.assertIn(
                f"| {label} | {first}/36 | {final}/36 | {times[0]} | {times[1]} |",
                readme,
            )

    def test_paired_changes_and_partial_pass_counts(self):
        trials = rows("trials.csv")
        expected = []
        for task in ("backlog", "union"):
            for lang in LANGUAGES:
                base, adapter = [
                    {
                        row["seed"]: float(row["pass_s"])
                        for row in trials
                        if row["confirmed"] == "True"
                        and row["task"] == task
                        and row["lang"] == lang
                        and row["model"] == model
                    }
                    for model in ("inkling", "thinkingless")
                ]
                paired = [adapter[s] - base[s] for s in base.keys() & adapter.keys()]
                expected.append(
                    f"{median(paired):+.2f} s".replace("-", "−")
                    if len(paired) == 3
                    else f"{len(base)}/3 → {len(adapter)}/3"
                )
        labels = [t.text for t in figure("thinkingless").findall("{*}text")]
        self.assertIn("Median paired change", labels)
        self.assertEqual(
            [s for s in labels if s.endswith(" s") or "/3 →" in s], expected
        )

    def test_queue_and_verdict_clocks(self):
        waits = {
            (r["lang"], r["seed"], r["case"]): float(r["p95_ms"])
            for r in rows("runtime.csv")
            if r["case"] in {"queue1", "queue32"}
        }
        self.assertEqual(len(waits), 36)
        ratios = [
            median(
                waits[lang, seed, "queue32"] / waits[lang, seed, "queue1"]
                for seed in ("4401", "4402", "4403")
            )
            for lang in LANGUAGES
        ]
        bounds = f"{min(ratios):.1f}×–{max(ratios):.1f}×"
        self.assertIn(bounds, figure("workers").attrib["aria-label"])
        self.assertIn(bounds, " ".join(figure("workers").itertext()))
        trials = rows("trials.csv")
        description = figure("feedback").attrib["aria-label"]
        self.assertIn("reply to verdict", description.lower())
        for lang, label in LANGUAGES.items():
            wait = median(
                float(r["pass_s"]) - float(r["response_s"])
                for r in trials
                if r["lang"] == lang and r["confirmed"] == "True"
            )
            self.assertIn(
                f"{label.split(',')[0]} verdict wait {wait:.2f} s.", description
            )

    def test_rebuild_figures(self):
        with tempfile.TemporaryDirectory() as work:
            subprocess.run(
                [sys.executable, "-B", ROOT / "scripts/e44c_figures.py", work],
                check=True,
            )
            for name in ("workers", "outcomes", "thinkingless", "feedback"):
                file = f"e44c-{name}.svg"
                self.assertEqual(
                    (ROOT / "figures" / file).read_bytes(),
                    (Path(work) / file).read_bytes(),
                )
                svg = figure(name)
                self.assertEqual(svg.attrib["role"], "img")
                self.assertTrue(svg.attrib["aria-label"])

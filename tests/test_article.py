"""Check the article tables against raw per-trial columns, before rounding."""

import csv
import re
import subprocess
import unittest
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
LANGS = {
    "blood": "Blood",
    "rust": "Rust",
    "cpp": "C++",
    "python": "Python",
    "js": "JavaScript",
}


def read(name):
    with (ROOT / f"results/e44/analysis/{name}.csv").open(newline="") as f:
        return list(csv.DictReader(f))


class Article(unittest.TestCase):
    def test_tables(self):
        agent = read("agent")
        runtime = read("runtime")
        blog = (ROOT / "BLOG.md").read_text().splitlines()
        for lang, name in LANGS.items():

            def values(rows, case, column, lang=lang):
                group = [r for r in rows if r["lang"] == lang and r["case"] == case]
                self.assertEqual(len(group), 3)
                return [float(r[column]) for r in group if r[column]]

            verdicts = []
            for task in ("backlog", "union", "retry"):
                passed = values(agent, task, "pass_s")
                time = f"{median(passed):.2f}" if passed else "—"
                verdicts.append(f"{len(passed)}/3 · {time}")
            compute = [
                f"{median(values(runtime, case, 'ms')):,.2f}"
                for case in ("backlog", "bins")
            ]
            fifo = [
                format(median(values(runtime, case, col)), spec)
                for col, spec in [("jobs_s", ",.0f"), ("p95_ms", ".3f")]
                for case in ("queue1", "queue32")
            ]
            expected = [
                "| " + " | ".join([name, *row]) + " |"
                for row in [verdicts, compute, fifo]
            ]
            self.assertCountEqual(
                [row for row in blog if row.startswith(f"| {name} |")], expected
            )

    def test_figure_files_and_document_links(self):
        docs = subprocess.check_output(
            ["git", "ls-files", "*.md"], text=True
        ).splitlines()
        for doc in docs:
            path = ROOT / doc
            for link in re.findall(r"\]\(([^)]+)\)", path.read_text()):
                if link.startswith(("https://", "#")):
                    continue
                dest = (path.parent / link.split("#")[0]).resolve()
                self.assertTrue(
                    dest.is_relative_to(ROOT) and dest.exists(), (doc, link)
                )
                if dest.suffix == ".png":
                    self.assertTrue(dest.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

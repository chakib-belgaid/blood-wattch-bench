"""Draw the three follow-up figures directly from the public trial CSVs."""

import argparse
import csv
from html import escape
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
MODELS = {"qwen4": "Qwen4", "glimmer": "Glimmer", "inkling": "Inkling"}
TASKS = {"backlog": "Queue", "union": "Intervals", "retry": "Scheduler"}
LANGS = {
    "blood": "Blood",
    "rust": "Rust",
    "cpp": "C++",
    "python": "Python",
    "js": "JavaScript",
}
SEEDS = ("4401", "4402", "4403")

# Inline in an article, the same SVGs use the surrounding paper and ink.
INK = "var(--ink,#29364b)"
NOTE = "var(--soft,#586376)"
GRID = "var(--line,#d6d2cf)"
RED = "var(--coral,#b31132)"
PAGE = "var(--page,#faf8f3)"


def trials(path):
    with (ROOT / path).open(newline="") as f:
        return {r["id"]: r for r in csv.DictReader(f)}


class Figure:
    def __init__(self, h, title, caption):
        self.height = h
        self.alt = [title, caption]
        self.parts = [f'<rect width="400" height="{h}" rx="7" fill="{PAGE}"/>']
        self.text(8, 21, title, size=15, bold=True)
        self.text(8, 41, caption, color=NOTE)

    def text(self, x, y, value, color=INK, size=13, anchor="start", bold=False):
        self.parts.append(
            f'<text x="{x:.2f}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
            f'font-weight="{650 if bold else 400}" fill="{color}">{escape(str(value))}</text>'
        )

    def line(self, x1, y1, x2, y2, color=GRID, width=1):
        self.parts.append(
            f'<line x1="{x1:.2f}" y1="{y1}" x2="{x2:.2f}" y2="{y2}" '
            f'stroke="{color}" stroke-width="{width}" stroke-linecap="round"/>'
        )

    def dot(self, x, y, filled=True, r=4):
        self.parts.append(
            f'<circle cx="{x:.2f}" cy="{y}" r="{r}" fill="{RED if filled else PAGE}" '
            f'stroke="{RED}" stroke-width="1.7"/>'
        )

    def svg(self):
        description = escape(" ".join(self.alt))
        return "\n".join(
            [
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 {self.height}" '
                'style="min-width:0;max-width:600px" role="img" '
                f'aria-label="{description}" font-family="system-ui,sans-serif">',
                *self.parts,
                "</svg>",
                "",
            ]
        )


def timing(data):
    fig = Figure(
        385,
        "Glimmer passed all nine Blood trials.",
        "Seconds to a pass. Dots show medians, lines show ranges.",
    )

    def x(t):
        return 89 + t * 0.84

    for t in range(0, 241, 60):
        fig.text(x(t), 66, t, NOTE, anchor="middle")
        fig.line(x(t), 75, x(t), 373)
    fig.text(392, 66, "Median", NOTE, anchor="end")
    for j, (task, name) in enumerate(TASKS.items()):
        top = 88 + j * 102
        fig.text(8, top, name, RED, 14, bold=True)
        for k, (model, label) in enumerate(MODELS.items()):
            y = top + 21 + k * 24
            fig.text(8, y + 4, label)
            subset = [data[f"{s}-{model}-{task}-blood"] for s in SEEDS]
            values = [float(r["pass_s"]) for r in subset if r["passed"] == "True"]
            if not values:
                fig.text(392, y + 4, "No pass", NOTE, anchor="end")
                fig.alt.append(f"{name}, {label}, no passes.")
                continue
            if len(values) != 3:
                raise ValueError("update figure for partially solved groups")
            mid = median(values)
            fig.line(x(min(values)), y, x(max(values)), y, RED, 2.4)
            for t in (min(values), max(values)):
                fig.line(x(t), y - 3, x(t), y + 3, RED, 1.5)
            fig.dot(x(mid), y)
            fig.text(392, y + 4, f"{mid:.2f} s", INK, 13.5, "end", True)
            fig.alt.append(f"{name}, {label}, {mid:.2f} seconds, three passes.")
    return fig.svg()


def outcomes(data):
    fig = Figure(
        530,
        "All 45 queue trials passed.",
        "Each mark shows one trial, in seed order from left to right.",
    )

    def mark(x, y, result):
        if result == 0:
            fig.line(x - 3, y - 3, x + 3, y + 3, NOTE, 1.8)
            fig.line(x - 3, y + 3, x + 3, y - 3, NOTE, 1.8)
        else:
            fig.dot(x, y, result == 1, 3.65)

    for x, how, label in [
        (13, 1, "First try"),
        (112, 2, "After a retry"),
        (258, 0, "No pass"),
    ]:
        mark(x, 62, how)
        fig.text(x + 12, 66, label)
    centers = (135, 233, 336)
    for x, label in zip(centers, TASKS.values(), strict=True):
        fig.text(x, 93, label, NOTE, anchor="middle", bold=True)
    for j, (model, label) in enumerate(MODELS.items()):
        top = 115 + j * 140
        group = [r for r in data.values() if r["model"] == model]
        passed = sum(r["passed"] == "True" for r in group)
        fig.line(8, top - 14, 392, top - 14)
        fig.text(8, top + 3, label, RED, 14, bold=True)
        fig.text(
            392,
            top + 3,
            f"{passed} of {len(group)} passed",
            RED,
            anchor="end",
            bold=True,
        )
        fig.alt.append(f"{label} passed {passed} of {len(group)}.")
        for k, (lang, name) in enumerate(LANGS.items()):
            y = top + 21 + 22 * k
            fig.text(8, y + 4, name)
            events = []
            for x, (task, task_name) in zip(centers, TASKS.items(), strict=True):
                count = retries = 0
                for i, seed in enumerate(SEEDS):
                    row = data[f"{seed}-{model}-{task}-{lang}"]
                    result = (
                        1
                        if row["first_pass"] == "True"
                        else 2
                        if row["passed"] == "True"
                        else 0
                    )
                    mark(x + (i - 1) * 16, y, result)
                    count += result != 0
                    retries += result == 2
                events.append(
                    f"{task_name} {count}"
                    + (f" ({retries} after retry)" if retries else "")
                )
            fig.alt.append(name + " passes, " + ", ".join(events) + ".")
    return fig.svg()


def timeline(data, pilot):
    fig = Figure(
        248,
        "The same replies passed on the first try.",
        "Qwen4 on the Blood queue. Seconds to the verdict.",
    )
    fig.dot(13, 63)
    fig.text(26, 67, "Fixed parser")
    fig.dot(171, 63, False)
    fig.text(184, 67, "Original parser")

    def x(t):
        return 64 + 9.0 * t

    for t in range(0, 36, 5):
        fig.line(x(t), 85, x(t), 218)
        fig.text(x(t), 238, t, NOTE, anchor="middle")
    for i, s in enumerate(SEEDS):
        y = 110 + i * 50
        old = float(pilot[f"{s}-backlog-blood"]["pass_s"])
        new = float(data[f"{s}-qwen4-backlog-blood"]["pass_s"])
        fig.text(8, y + 4, f"Run {i + 1}")
        fig.line(x(new), y, x(old), y, NOTE, 1.6)
        fig.dot(x(new), y)
        fig.dot(x(old), y, False)
        fig.text(x(new), y - 10, f"{new:.2f}", RED, 13.5, "middle", True)
        fig.text(
            x(old),
            y - 10,
            f"{old:.2f}",
            INK,
            13.5,
            "start" if i == 2 else "middle",
            True,
        )
        fig.alt.append(f"Run {i + 1}, original {old:.2f}, fixed {new:.2f}.")
    return fig.svg()


def figures():
    data = trials("results/e44b/analysis/trials.csv")
    pilot = trials("results/e44/analysis/agent.csv")
    return {
        "timing": timing(data),
        "outcomes": outcomes(data),
        "parser": timeline(data, pilot),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, nargs="?", default=ROOT / "figures")
    dest = parser.parse_args().out
    dest.mkdir(parents=True, exist_ok=True)
    for name, svg in figures().items():
        (dest / f"{name}.svg").write_text(svg)

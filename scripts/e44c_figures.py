"""Draw the six-language E44c performance figures from the public CSVs."""

import argparse
import csv
import json
from html import escape
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
ANALYSIS = ROOT / "results/e44c/analysis"

MODELS = {
    "glimmer": "Glimmer",
    "qwen4": "Qwen4",
    "thinkingless": "Thinkingless",
    "inkling": "Inkling",
}
TASKS = {"backlog": "Queue", "union": "Intervals", "retry": "Scheduler"}
LANGS = {
    "blood": "Blood",
    "rattle": "Rattle",
    "rust": "Rust",
    "cpp": "C++20",
    "python": "CPython",
    "js": "Node.js",
}
SEEDS = ("4401", "4402", "4403")

# Keep the exact paper-and-ink palette used by results_figures.py.
INK = "var(--ink,#29364b)"
NOTE = "var(--soft,#586376)"
GRID = "var(--line,#d6d2cf)"
RED = "var(--coral,#b31132)"
PAGE = "var(--page,#faf8f3)"


def read_csv(name):
    with (ANALYSIS / name).open(newline="") as f:
        return list(csv.DictReader(f))


def read_summary():
    return json.loads((ANALYSIS / "summary.json").read_text())


class Figure:
    def __init__(self, w, h, title, caption, max_width=660):
        self.width = w
        self.height = h
        self.max_width = max_width
        self.alt = [title, caption]
        self.parts = [f'<rect width="{w}" height="{h}" rx="7" fill="{PAGE}"/>']
        self.text(12, 23, title, size=15, bold=True)
        self.text(12, 42, caption, color=NOTE, size=12)

    def text(self, x, y, value, color=INK, size=12.5, anchor="start", bold=False):
        self.parts.append(
            f'<text x="{x:.2f}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
            f'font-weight="{650 if bold else 400}" fill="{color}">{escape(str(value))}</text>'
        )

    def line(self, x1, y1, x2, y2, color=GRID, width=1, dash=None):
        extra = f' stroke-dasharray="{dash}"' if dash else ""
        self.parts.append(
            f'<line x1="{x1:.2f}" y1="{y1}" x2="{x2:.2f}" y2="{y2}" '
            f'stroke="{color}" stroke-width="{width}" stroke-linecap="round"{extra}/>'
        )

    def rect(
        self, x, y, w, h, fill, rx=2.5, opacity=1.0, stroke=None, stroke_width=1.4
    ):
        attrs = [
            f'x="{x:.2f}"',
            f'y="{y:.2f}"',
            f'width="{max(w, 0.5):.2f}"',
            f'height="{h:.2f}"',
            f'rx="{rx}"',
            f'fill="{fill}"',
        ]
        if opacity < 1.0:
            attrs.append(f'fill-opacity="{opacity:.2f}"')
        if stroke:
            attrs.append(f'stroke="{stroke}" stroke-width="{stroke_width}"')
        self.parts.append(f"<rect {' '.join(attrs)}/>")

    def dot(self, x, y, filled=True, r=4, color=RED):
        self.parts.append(
            f'<circle cx="{x:.2f}" cy="{y}" r="{r}" fill="{color if filled else PAGE}" '
            f'stroke="{color}" stroke-width="1.7"/>'
        )

    def svg(self):
        description = escape(" ".join(self.alt))
        return "\n".join(
            [
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.width} {self.height}" '
                f'style="min-width:0;max-width:{self.max_width}px" role="img" '
                f'aria-label="{description}" font-family="system-ui,sans-serif">',
                *self.parts,
                "</svg>",
                "",
            ]
        )


def workers_fig(worker_rows, queue_ratios):
    by_key = {(r["case"], r["lang"]): r for r in worker_rows}
    p95 = {
        row["lang"]: float(row["median_32_over_1"])
        for row in queue_ratios
        if row["metric"] == "p95_ms"
    }
    if p95.keys() != LANGS.keys():
        raise ValueError("Missing or unexpected worker in p95 ratios")
    fig = Figure(
        480,
        466,
        "Rattle took less time than Blood on four of six tests.",
        "Intel i7-11700F, three seeds. Rattle vs Rust was inconclusive.",
    )

    # Panel A: Long backlog (1.07B updates, 5 fast languages)
    fig.text(
        12, 68, "Long backlog, 1.07B updates (ms · lower is better)", RED, 13, bold=True
    )
    left, right = 88, 396
    max_ms = 1600.0

    def x_ms(ms):
        return left + (ms / max_ms) * (right - left)

    for tick in (0, 400, 800, 1200, 1600):
        fig.text(x_ms(tick), 86, f"{tick:,}", NOTE, 11, anchor="middle")
        fig.line(x_ms(tick), 92, x_ms(tick), 214)

    fast_order = ["rattle", "rust", "cpp", "blood", "js"]
    for i, lang in enumerate(fast_order):
        y = 104 + i * 22
        ms = float(by_key[("long-backlog", lang)]["ms"])
        color = RED if lang == "rattle" else INK if lang == "blood" else NOTE
        opacity = 1.0 if lang in {"rattle", "blood"} else 0.45
        fig.text(12, y + 4, LANGS[lang], INK, 12.5, bold=lang in {"rattle", "blood"})
        fig.rect(left, y - 6, x_ms(ms) - left, 12, color, rx=2.5, opacity=opacity)
        fig.text(
            468,
            y + 4,
            f"{ms:,.1f} ms",
            color if lang in {"rattle", "blood"} else INK,
            12,
            anchor="end",
            bold=lang in {"rattle", "blood"},
        )
        fig.alt.append(f"Long backlog {LANGS[lang]} {ms:,.1f} ms.")

    py_short = float(by_key[("backlog", "python")]["ms"])
    fig.text(
        12,
        228,
        f"CPython ran only the short backlog. Its median was {py_short:,.1f} ms.",
        NOTE,
        11,
    )

    # Panel B: FIFO queue throughput at depth 1 -> 32
    fig.line(12, 244, 468, 244)
    fig.text(
        12,
        266,
        "FIFO queue, 4,096 jobs (jobs/s · higher is better)",
        RED,
        13,
        bold=True,
    )
    fig.dot(286, 286, filled=False, r=3.8, color=INK)
    fig.text(296, 290, "Depth 1", NOTE, 11.5)
    fig.dot(364, 286, filled=True, r=3.8, color=RED)
    fig.text(374, 290, "Depth 32", NOTE, 11.5)

    max_tput = 100000.0

    def x_tp(v):
        return left + (v / max_tput) * (right - left)

    for tick in (0, 25000, 50000, 75000, 100000):
        label = "0" if tick == 0 else f"{tick // 1000}k"
        fig.text(x_tp(tick), 308, label, NOTE, 11, anchor="middle")
        fig.line(x_tp(tick), 314, x_tp(tick), 438)
    fig.text(468, 308, "Depth 32", NOTE, 11, anchor="end")

    fifo_order = ["rattle", "rust", "cpp", "blood", "js", "python"]
    for i, lang in enumerate(fifo_order):
        y = 326 + i * 20
        j1 = float(by_key[("queue1", lang)]["jobs_s"])
        j32 = float(by_key[("queue32", lang)]["jobs_s"])
        accent = RED if lang == "rattle" else INK if lang == "blood" else NOTE
        fig.text(12, y + 4, LANGS[lang], INK, 12.5, bold=lang in {"rattle", "blood"})
        fig.line(x_tp(j1), y, x_tp(j32), y, accent, 2.2)
        fig.dot(x_tp(j1), y, filled=False, r=3.8, color=accent)
        fig.dot(x_tp(j32), y, filled=True, r=3.8, color=accent)
        fig.text(
            468,
            y + 4,
            f"{j32:,.0f}/s",
            accent if lang in {"rattle", "blood"} else INK,
            11.8,
            anchor="end",
            bold=lang in {"rattle", "blood"},
        )
        fig.alt.append(f"FIFO {LANGS[lang]} {j1:,.0f} to {j32:,.0f} jobs/s.")

    bounds = f"{min(p95.values()):.1f}×–{max(p95.values()):.1f}×"
    note = f"The p95 wait rose {bounds} from depth 1 to 32. Lower is better."
    fig.text(12, 454, note, NOTE, 12)
    fig.alt.append(note)
    return fig.svg()


def outcomes_fig(trial_rows, summary):
    by_id = {r["id"]: r for r in trial_rows}
    failed_pct = 100.0 * summary["failed_s"] / summary["all_s"]
    fig = Figure(
        460,
        742,
        f"{summary['confirmed']} of {summary['trials']} trials passed; failures took {failed_pct:.1f}% of time.",
        "4 models × 6 languages × 3 tasks × 3 seeds. Higher pass count is better.",
    )

    def mark(x, y, result):
        if result == 0:
            fig.line(x - 3, y - 3, x + 3, y + 3, NOTE, 1.7)
            fig.line(x - 3, y + 3, x + 3, y - 3, NOTE, 1.7)
        else:
            fig.dot(x, y, filled=(result == 1), r=3.6, color=RED)

    for x, how, label in [
        (16, 1, "First try"),
        (114, 2, "After retry"),
        (232, 0, "No pass"),
    ]:
        mark(x, 62, how)
        fig.text(x + 11, 66, label, INK, 12)

    centers = (158, 272, 390)
    for x, label in zip(centers, TASKS.values(), strict=True):
        fig.text(x, 92, label, NOTE, 12, anchor="middle", bold=True)

    for j, (model, label) in enumerate(MODELS.items()):
        top = 112 + j * 158
        mstat = summary["by_model"][model]
        fail_min = mstat["failed_s"] / 60.0
        tot_min = mstat["all_s"] / 60.0
        fig.line(12, top - 14, 448, top - 14)
        fig.text(12, top + 3, label, RED, 13.5, bold=True)
        fig.text(
            448,
            top + 3,
            f"{mstat['confirmed']}/54 passed · {fail_min:.1f}/{tot_min:.1f} min failed",
            RED if mstat["failed"] == 0 else INK,
            11.8,
            anchor="end",
            bold=True,
        )
        fig.alt.append(
            f"{label} passed {mstat['confirmed']} of 54, {fail_min:.1f} of {tot_min:.1f} min failed."
        )
        for k, (lang, name) in enumerate(LANGS.items()):
            y = top + 22 + 21 * k
            fig.text(12, y + 4, name, INK, 12)
            for x, task in zip(centers, TASKS.keys(), strict=True):
                for i, seed in enumerate(SEEDS):
                    row = by_id[f"{seed}-{model}-{task}-{lang}"]
                    result = (
                        1
                        if row["first_pass"] == "True"
                        else 2
                        if row["confirmed"] == "True"
                        else 0
                    )
                    mark(x + (i - 1) * 16, y, result)

    return fig.svg()


def thinkingless_fig(think_rows, pair_rows):
    decisions = {
        (r["task"], r["lang"]): r["decision"]
        for r in pair_rows
        if r["A"] == "inkling" and r["B"] == "thinkingless"
    }
    shared = [r for r in think_rows if r["confirmed"] == "both"]

    def paired_change(row):
        return float(row["thinkingless_pass_s"]) - float(row["inkling_pass_s"])

    faster = sum(paired_change(r) < 0 for r in shared)
    med_save = -median(paired_change(r) for r in shared)

    fig = Figure(
        480,
        506,
        f"Thinkingless was faster on {faster} of {len(shared)} shared passes.",
        f"Median saving across all {len(shared)} pairs that passed both ways was {med_save:.2f} s.",
    )
    fig.dot(16, 62, filled=True, r=3.8, color=RED)
    fig.text(27, 66, "Thinkingless (scale 1)", INK, 11.8)
    fig.dot(186, 62, filled=False, r=3.8, color=INK)
    fig.text(197, 66, "Base Inkling", INK, 11.8)
    fig.line(292, 62, 314, 62, RED, 2.4)
    fig.text(322, 66, "Cleared the timing rule", NOTE, 11.5)

    left, right = 88, 330
    max_s = 140.0

    def x_s(s):
        return left + (s / max_s) * (right - left)

    fig.text(12, 90, "Median verdict time (s) · lower is better", INK, 12, bold=True)
    fig.text(468, 90, "Median paired change", INK, 12, anchor="end", bold=True)
    for tick in range(0, 141, 20):
        fig.text(x_s(tick), 108, tick, NOTE, 11, anchor="middle")
        fig.line(x_s(tick), 114, x_s(tick), 434)
    fig.text(468, 108, "Negative is faster", NOTE, 11, anchor="end")

    y = 130
    for task, tlabel in (("backlog", "Queue"), ("union", "Intervals")):
        fig.text(12, y, tlabel, RED, 13, bold=True)
        y += 20
        for lang, llabel in LANGS.items():
            group = [r for r in think_rows if r["task"] == task and r["lang"] == lang]
            base_vals = [
                float(r["inkling_pass_s"]) for r in group if r["inkling_pass_s"]
            ]
            adpt_vals = [
                float(r["thinkingless_pass_s"])
                for r in group
                if r["thinkingless_pass_s"]
            ]
            b_med = median(base_vals)
            a_med = median(adpt_vals)
            cleared = decisions[(task, lang)] == "B faster"
            fig.text(12, y + 4, llabel, INK, 12, bold=cleared)
            changes = [paired_change(r) for r in group if r["confirmed"] == "both"]
            if len(changes) == len(SEEDS):
                fig.line(
                    x_s(a_med),
                    y,
                    x_s(b_med),
                    y,
                    RED if cleared else NOTE,
                    2.4 if cleared else 1.5,
                )
                tag = f"{median(changes):+.2f} s".replace("-", "−")
            else:
                tag = f"{len(base_vals)}/3 → {len(adpt_vals)}/3"
            fig.dot(x_s(b_med), y, filled=False, r=3.8, color=INK)
            fig.dot(x_s(a_med), y, filled=True, r=3.8, color=RED)
            fig.text(
                468,
                y + 4,
                tag,
                RED if cleared else NOTE,
                11.8,
                anchor="end",
                bold=cleared,
            )
            fig.alt.append(
                f"{tlabel} in {llabel}. Base {b_med:.1f} s, Thinkingless {a_med:.1f} s. "
                + (
                    f"Median paired change {tag}."
                    if len(changes) == len(SEEDS)
                    else f"Pass counts {tag}."
                )
            )
            y += 21
        y += 10

    fig.line(12, 444, 468, 444)
    for y, note in (
        (460, "Dots show separate medians. Changes pair the same seed first."),
        (478, "Change = Thinkingless − base. Incomplete rows show pass counts."),
        (496, "On the scheduler both passed 0 of 18 trials across six languages."),
    ):
        fig.text(12, y, note, NOTE, 12)
        fig.alt.append(note)
    return fig.svg()


def feedback_fig(summary):
    by_lang = summary["by_language"]
    rattle = by_lang["rattle"]["verdict_wait_s_median"]
    blood = by_lang["blood"]["verdict_wait_s_median"]
    fig = Figure(
        480,
        438,
        f"Reply to verdict took {rattle:.2f} s in Rattle and {blood:.2f} s in Blood.",
        "Medians for passes include transport, sandbox setup, builds and tests.",
    )

    # Panel A: Verdict wait (s)
    fig.text(
        12,
        68,
        "Median wait from reply to verdict (s · lower is better)",
        RED,
        13,
        bold=True,
    )
    left, right = 88, 396
    max_w = 3.0

    def x_w(v):
        return left + (v / max_w) * (right - left)

    for tick in (0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0):
        fig.text(x_w(tick), 86, f"{tick:.1f}", NOTE, 11, anchor="middle")
        fig.line(x_w(tick), 92, x_w(tick), 220)

    wait_order = ["rattle", "python", "js", "rust", "cpp", "blood"]
    for i, lang in enumerate(wait_order):
        y = 104 + i * 20
        val = by_lang[lang]["verdict_wait_s_median"]
        color = RED if lang == "rattle" else INK if lang == "blood" else NOTE
        opacity = 1.0 if lang in {"rattle", "blood"} else 0.45
        fig.text(12, y + 4, LANGS[lang], INK, 12.2, bold=lang in {"rattle", "blood"})
        fig.rect(left, y - 6, x_w(val) - left, 11.5, color, rx=2.5, opacity=opacity)
        fig.text(
            468,
            y + 4,
            f"{val:.2f} s",
            color if lang in {"rattle", "blood"} else INK,
            11.8,
            anchor="end",
            bold=lang in {"rattle", "blood"},
        )
        fig.alt.append(f"{LANGS[lang]} verdict wait {val:.2f} s.")

    # Panel B: First-try vs retry passes out of 36
    fig.line(12, 236, 468, 236)
    fig.text(
        12,
        258,
        "Confirmed passes out of 36 trials (higher is better)",
        RED,
        13,
        bold=True,
    )
    fig.rect(252, 271, 12, 10, RED, rx=2)
    fig.text(270, 280, "First try", INK, 11.5)
    fig.rect(344, 271, 12, 10, PAGE, rx=2, stroke=RED, stroke_width=1.5)
    fig.text(362, 280, "Added by retries", INK, 11.5)

    def x_p(n):
        return left + (n / 36.0) * (right - left)

    for tick in (0, 9, 18, 27, 36):
        fig.text(x_p(tick), 300, tick, NOTE, 11, anchor="middle")
        fig.line(x_p(tick), 306, x_p(tick), 426)

    pass_order = ["python", "js", "rust", "cpp", "rattle", "blood"]
    for i, lang in enumerate(pass_order):
        y = 318 + i * 19
        first = by_lang[lang]["first"]
        total = by_lang[lang]["confirmed"]
        retry = total - first
        fig.text(12, y + 4, LANGS[lang], INK, 12.2, bold=lang in {"rattle", "blood"})
        fig.rect(left, y - 6, x_p(first) - left, 11.5, RED, rx=2)
        if retry > 0:
            fig.rect(
                x_p(first) + 1.5,
                y - 6,
                x_p(total) - x_p(first) - 1.5,
                11.5,
                PAGE,
                rx=2,
                stroke=RED,
                stroke_width=1.5,
            )
        fig.text(
            468,
            y + 4,
            f"{first}→{total}/36",
            RED if lang == "rattle" else INK,
            11.8,
            anchor="end",
            bold=lang in {"rattle", "blood"},
        )
        fig.alt.append(f"{LANGS[lang]} passed {first} first try, {total} of 36 final.")

    return fig.svg()


def figures():
    return {
        "e44c-workers": workers_fig(
            read_csv("worker-summary.csv"), read_csv("queue-ratios.csv")
        ),
        "e44c-outcomes": outcomes_fig(read_csv("trials.csv"), read_summary()),
        "e44c-thinkingless": thinkingless_fig(
            read_csv("thinkingless.csv"), read_csv("model-pairs.csv")
        ),
        "e44c-feedback": feedback_fig(read_summary()),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, nargs="?", default=ROOT / "figures")
    dest = parser.parse_args().out
    dest.mkdir(parents=True, exist_ok=True)
    for name, svg in figures().items():
        (dest / f"{name}.svg").write_text(svg)

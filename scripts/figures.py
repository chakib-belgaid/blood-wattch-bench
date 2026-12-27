"""Draw the article figures from archived trial and attempt data."""

import csv
from pathlib import Path

import matplotlib as mpl
from matplotlib.figure import Figure

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "results/e44"
FIGURES = ROOT / "figures"
LANGS = {
    "blood": "Blood",
    "rust": "Rust",
    "cpp": "C++",
    "python": "Python",
    "js": "JavaScript",
}
SEEDS = ["4401", "4402", "4403"]
INK = "#162e36"
MUTED = "#49626b"
PAPER = "#fcfbf7"
LINE = "#d9dfdd"
BLUE = "#006c75"
RED = "#b4391b"
MONO = "DejaVu Sans Mono"
mpl.rcParams.update(
    {"text.color": INK, "font.family": "DejaVu Sans", "axes.facecolor": PAPER}
)


def read(name):
    with (DATA / name).open(newline="") as f:
        return list(csv.DictReader(f))


def frame(title, height):
    fig = Figure(figsize=(10.5, height), dpi=156, facecolor=PAPER)
    fig.text(0.046, 1 - 0.45 / height, title, size=17.5, weight="bold")
    return fig


def grid(fig, box, xlim, ticks, marks, n):
    ax = fig.add_axes(box)
    ax.set(
        xlim=xlim, ylim=(n - 0.47, -0.53), xticks=ticks, xticklabels=marks, yticks=[]
    )
    ax.tick_params(axis="x", colors=MUTED, labelsize=10, length=0, pad=8)
    ax.spines[:].set_visible(False)
    ax.grid(axis="x", color=LINE, lw=0.8)
    ax.set_axisbelow(True)
    return ax


def dot(ax, x, y, color, shape="o"):
    ax.plot(
        x,
        y,
        marker=shape,
        color=color,
        ms=10,
        mec=PAPER,
        mew=1.2,
        zorder=5,
        clip_on=False,
    )


def timeline():
    data = read("diagnostic/attempts.csv")
    fig = frame("When did Qwen4 have a passing Blood function?", 4.65)
    fig.text(
        0.046,
        0.805,
        "Backlog task   /   Seconds from the first request",
        color=MUTED,
        size=11.5,
    )
    ax = grid(
        fig,
        [0.165, 0.24, 0.77, 0.45],
        (0, 35),
        range(0, 36, 5),
        [str(t) for t in range(0, 36, 5)],
        3,
    )
    for i, seed in enumerate(SEEDS):
        group = [r for r in data if r["id"] == seed + "-backlog-blood"]
        (first,) = [r for r in group if r["earliest_passing_text"] == "True"]
        (last,) = [r for r in group if r["v1"] == "pass"]
        a, b = float(first["received_s"]), float(last["verdict_s"])
        ax.text(
            -0.8, i, f"Seed {seed}", ha="right", va="center", size=11, weight="bold"
        )
        ax.plot([0, a], [i, i], color=BLUE, lw=2.2, solid_capstyle="butt")
        ax.plot([a, b], [i, i], color=RED, lw=2.2, solid_capstyle="butt")
        dot(ax, a, i, BLUE)
        dot(ax, b, i, RED, "D")
        for t, color, align, offset in [(a, BLUE, "right", 3), (b, RED, "left", -3)]:
            ax.annotate(
                f"{t:.2f}",
                (t, i),
                xytext=(offset, 10),
                textcoords="offset points",
                ha=align,
                va="bottom",
                fontsize=11.5,
                weight="bold",
                color=color,
            )
        if len(group) > 1:
            ax.text(
                (a + b) / 2,
                i - 0.17,
                f"{len(group) - 1} retries",
                color=MUTED,
                ha="center",
                va="bottom",
                size=10.5,
            )
    fig.text(
        0.046,
        0.054,
        "●   Passing response received, verified on replay",
        size=10.8,
        color=BLUE,
        weight="bold",
    )
    fig.text(
        0.608,
        0.054,
        "◆   Live controller accepted code",
        size=10.8,
        color=RED,
        weight="bold",
    )
    return fig


def queue():
    rows = {(r["lang"], r["seed"], r["case"]): r for r in read("analysis/runtime.csv")}
    fig = frame("What changed with 32 jobs in flight instead of one?", 5.15)
    fig.text(
        0.046,
        0.809,
        "One worker   /   4,096 jobs   /   Each ratio compares the same input at both limits",
        color=MUTED,
        size=11.2,
    )
    for key, label, x, color, ticks, limits in [
        ("jobs_s", "Throughput", 0.18, BLUE, [1, 1.2, 1.4, 1.6], (0.98, 1.64)),
        (
            "p95_ms",
            "95th percentile latency",
            0.606,
            RED,
            [14, 16, 18, 20, 22],
            (13.45, 22.55),
        ),
    ]:
        fig.text(x, 0.703, label, weight="bold", size=12.5, color=color)
        ax = grid(
            fig, [x, 0.211, 0.271, 0.446], limits, ticks, [f"{t:g}×" for t in ticks], 5
        )
        for i, (lang, name) in enumerate(LANGS.items()):
            ratios = [
                float(rows[lang, seed, "queue32"][key])
                / float(rows[lang, seed, "queue1"][key])
                for seed in SEEDS
            ]
            lo, mid, hi = sorted(ratios)
            if key == "jobs_s":
                ax.text(
                    -0.052,
                    i,
                    name,
                    ha="right",
                    va="center",
                    transform=ax.get_yaxis_transform(),
                    size=11.5,
                    weight="bold",
                )
            ax.plot([lo, hi], [i, i], color=color, lw=1.75, marker="|", ms=9, mew=1.4)
            dot(ax, mid, i, color)
            ax.text(
                1.05,
                i,
                f"{mid:.2f}×",
                ha="left",
                va="center",
                size=11.5,
                color=color,
                weight="bold",
                transform=ax.get_yaxis_transform(),
                family=MONO,
            )
    fig.text(
        0.046,
        0.047,
        "Dots show the median of three paired ratios. Lines span the observed minimum and maximum.",
        color=MUTED,
        size=10.5,
    )
    return fig


def retry():
    rows = read("analysis/agent.csv")
    fig = frame("Only four of 15 retry schedulers passed", 5.5)
    fig.text(
        0.046,
        0.823,
        "Seconds to the final verdict, including unsuccessful attempts",
        color=MUTED,
        size=11.2,
    )
    ax = grid(
        fig,
        [0.18, 0.207, 0.757, 0.55],
        (0, 162),
        range(0, 161, 20),
        [str(i) for i in range(0, 161, 20)],
        5,
    )
    for i, (lang, name) in enumerate(LANGS.items()):
        group = sorted(
            (r for r in rows if r["case"] == "retry" and r["lang"] == lang),
            key=lambda r: r["seed"],
        )
        if [r["seed"] for r in group] != SEEDS:
            raise ValueError("unexpected retry inputs")
        ax.text(
            -0.023,
            i,
            name,
            ha="right",
            va="center",
            transform=ax.get_yaxis_transform(),
            size=11.5,
            weight="bold",
        )
        for j, r in enumerate(group):
            y = i + (j - 1) * 0.233
            passed = r["passed"] == "True"
            end = float(r["spent_s"])
            color = BLUE if passed else RED
            ax.plot([0, end], [y, y], color=color, lw=1.5, alpha=0.52)
            dot(ax, end, y, color, "o" if passed else "X")
        if i + 1 < len(LANGS):
            ax.axhline(i + 0.5, color=LINE, lw=0.8, zorder=0)
    fig.text(0.046, 0.048, "●   Passed", weight="bold", color=BLUE, size=11)
    fig.text(0.198, 0.048, "✖   Unsolved", weight="bold", color=RED, size=11)
    fig.text(
        0.447,
        0.048,
        "Seeds 4401, 4402 and 4403 from top to bottom",
        color=MUTED,
        size=10.9,
    )
    return fig


if __name__ == "__main__":
    FIGURES.mkdir(exist_ok=True)
    for make in [timeline, retry, queue]:
        make().savefig(
            FIGURES / (make.__name__ + ".png"), metadata={"Software": "Wattch Lab"}
        )

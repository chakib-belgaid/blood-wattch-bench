"""Put Qwen4 response receipt and live acceptance on the same elapsed clock."""

import csv
from collections import defaultdict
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
TASKS = {
    "backlog": "Bounded backlog",
    "union": "Interval union",
    "retry": "Retry scheduler",
}


def trials(folder):
    attempts = defaultdict(list)
    with (folder / "diagnostic/attempts.csv").open(newline="") as f:
        for attempt in csv.DictReader(f):
            attempts[attempt["id"]].append(attempt)
    with (folder / "analysis/agent.csv").open(newline="") as f:
        for trial in csv.DictReader(f):
            group = attempts.pop(trial["id"])
            accepted = trial["passed"] == "True"
            matches = [a for a in group if a["earliest_passing_text"] == "True"]
            if (
                len(group) != int(trial["attempts"])
                or len(matches) != int(accepted)
                or (group[-1]["v1"] == "pass") != accepted
                or float(group[-1]["verdict_s"]) != float(trial["spent_s"])
                or (accepted and trial["spent_s"] != trial["pass_s"])
            ):
                raise ValueError(f"Inconsistent trial {trial['id']}")
            yield {
                "task": trial["case"],
                "lang": trial["lang"],
                "id": trial["id"],
                "first": group[0]["v1"] == "pass",
                "received": float(matches[0]["received_s"]) if accepted else None,
                "pass": float(trial["pass_s"]) if accepted else None,
                "spent": float(trial["spent_s"]),
            }
    if attempts:
        raise ValueError("unmatched attempts")


def timing(rows, key):
    values = [r[key] for r in rows if r[key] is not None]
    return f"{median(values):.2f}" if values else "—"


def report(folder):
    rows = list(trials(folder))
    failed = [r for r in rows if r["pass"] is None]
    all_minutes = sum(r["spent"] for r in rows) / 60
    failed_minutes = sum(r["spent"] for r in failed) / 60
    lines = [
        "# How long did Qwen4 take to produce passing code?",
        "",
        f"The live controller accepted {len(rows) - len(failed)} of {len(rows)} trials. "
        f"The {len(failed)} unsolved trials accounted for **{failed_minutes:.1f} of {all_minutes:.1f} minutes** "
        "inside the timed loop. The model was already loaded and GPU activity was high.",
        "",
        "Both clocks start at the initial request and include prior failed attempts. "
        "Times are in seconds. Each median uses only successful trials, with no value for an unsolved group.",
        "",
        "* **Response** ends when the earliest answer found to pass reaches the client. "
        "It is a retrospective measurement from saved text, before checking that answer.",
        "* **Live pass** ends when the original controller accepts a submission. "
        "It includes sandbox startup, compilation and testing. First try and by third use the original verdicts.",
        "* **Unsolved** is the total time spent in unsuccessful trials, with all attempts counted.",
        "",
    ]
    for task, title in TASKS.items():
        lines.extend(
            [
                f"## {title}",
                "",
                "| Language | First try | By third | Median response | Median live pass | Unsolved, total |",
                "|---|---:|---:|---:|---:|---:|",
            ]
        )
        for lang, name in LANGS.items():
            group = [r for r in rows if r["task"] == task and r["lang"] == lang]
            if len(group) != 3:
                raise ValueError("incomplete task group")
            first = sum(r["first"] for r in group)
            solved = sum(r["pass"] is not None for r in group)
            cost = sum(r["spent"] for r in group if r["pass"] is None)
            lines.append(
                f"| {name} | {first}/3 | {solved}/3 | {timing(group, 'received')} | {timing(group, 'pass')} | {cost:.2f} |"
            )
        lines.append("")
    lines.extend(
        [
            "## Why the Blood backlog numbers differ",
            "",
            "The original parser discarded function signatures written on the same line as the opening Markdown fence. "
            "For two trials, the first answer passed 1,200 checks when extracted intact. In both, the live controller "
            "accepted a later answer after two retries. The remaining seven affected answers still failed to compile.",
            "",
            "A corrected live controller could have sent different feedback or stopped sooner. "
            "There is no measured live time for that alternative.",
            "",
            "[Recorded trials](analysis/agent.csv) · [Attempts](diagnostic/attempts.csv) · [Extraction audit](parser-audit.txt) · [Challenge checks](verification.txt)",
        ]
    )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    print(report(ROOT / "results/e44"), end="")

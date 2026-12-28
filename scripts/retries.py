"""Descriptive breakdown of the second and third tries in the corrected run."""

import csv
import hashlib
import json
import tarfile
from collections import Counter
from decimal import Decimal
from pathlib import Path

MODELS = {"qwen4": "Qwen4", "glimmer": "Muse Glimmer 1.5", "inkling": "Inkling 2 Mini"}
EVIDENCE = Path(__file__).resolve().parents[1] / "results/e44b/evidence"


def seconds(rows):
    return sum((Decimal(r["attempt_s"]) for r in rows), Decimal(0))


def successes(rows):
    return sum(r["verdict"] == "pass" for r in rows)


def first_empty(attempts):
    """A length stop can also leave partial code. Check the actual final text."""
    for number, attempt in enumerate(attempts, 1):
        if attempt["judge"]["verdict"] != "length":
            continue
        choice = attempt["reply"]["choices"][0]
        if (
            choice["finish_reason"] == "length"
            and attempt["reply"]["usage"]["completion_tokens"]
            == attempt["request"]["max_tokens"]
            and not choice["message"]["content"]
        ):
            return number
    return None


def inkling_stops(trials):
    stops = {}
    inkling = {k: t for k, t in trials.items() if t["model"] == "inkling"}
    for seed in sorted({t["seed"] for t in inkling.values()}):
        folder = EVIDENCE / f"{seed}-inkling"
        hashes = json.loads((folder / "agent.sha256.json").read_bytes())
        with tarfile.open(folder / "agent.tar.gz") as tape:
            for name, trial in inkling.items():
                if trial["seed"] != seed:
                    continue
                member = f"agent/cells/{name}.json"
                raw = tape.extractfile(member).read()
                if hashlib.sha256(raw).hexdigest() != hashes[member]:
                    raise ValueError(f"changed evidence for {name}")
                rows = json.loads(raw)["attempts"]
                if "/".join(r["judge"]["verdict"] for r in rows) != trial["outcomes"]:
                    raise ValueError(f"changed outcomes for {name}")
                if stop := first_empty(rows):
                    stops[name] = stop
    return stops


def after_empty(trials, attempts):
    stops = inkling_stops(trials)
    later = [
        a for a in attempts if a["id"] in stops and int(a["attempt"]) > stops[a["id"]]
    ]
    total = round(seconds(later))
    lines = [
        "## After an empty answer",
        "",
        f"In {len(stops)} Inkling trials, at least one attempt used the full budget and returned empty final text. "
        f"The {len(later)} attempts after the first such reply in each trial took {total // 60} minutes and {total % 60} seconds and added {successes(later)} passes.",
        "",
        "| Task | Affected trials | Later attempts | Later passes | Later seconds |",
        "|---|---:|---:|---:|---:|",
    ]
    for task in ("backlog", "union", "retry"):
        ids = {tid for tid in stops if trials[tid]["task"] == task}
        subset = [a for a in later if a["id"] in ids]
        lines.append(
            f"| {task} | {len(ids)} | {len(subset)} | {successes(subset)} | {seconds(subset):.2f} |"
        )
    lines += [
        "",
        "I checked final text in the [recordings](evidence) because a length stop can leave a partial answer. "
        "I counted from the verdict on the first empty length stop to the end of each trial. "
        "The two later passes were both in Blood, on the queue and interval problems for seed 4401. "
        "These durations are included in retry time above. I did not test a different stopping rule.",
        "",
    ]
    return lines


def retry_report(folder):
    with (folder / "trials.csv").open(newline="") as f:
        trials = {r["id"]: r for r in csv.DictReader(f)}
    with (folder / "attempts.csv").open(newline="") as f:
        attempts = list(csv.DictReader(f))
    counts = Counter(r["id"] for r in attempts)
    if counts != {k: int(v["attempts"]) for k, v in trials.items()}:
        raise ValueError("attempt coverage")
    elapsed = sum(Decimal(r["spent_s"]) for r in trials.values())
    if abs(seconds(attempts) - elapsed) > Decimal("0.000001"):
        raise ValueError("clock mismatch")
    retries = [a for a in attempts if a["attempt"] != "1"]
    extra = successes(retries)
    average = round(seconds(retries) / extra)
    lines = [
        "# What did retries buy?",
        "",
        f"Across {len(trials)} trials, {len(retries)} retries took {seconds(retries) / 60:.2f} minutes and added {extra} passes. "
        f"Dividing the total retry time by those extra passes gives {average // 60} minutes and {average % 60} seconds per additional pass.",
        "",
        "| Attempt | Tries | Passes added | Minutes |",
        "|---|---:|---:|---:|",
    ]
    for n in ("1", "2", "3"):
        subset = [a for a in attempts if a["attempt"] == n]
        lines.append(
            f"| {n} | {len(subset)} | {successes(subset)} | {seconds(subset) / 60:.2f} |"
        )
    lines += [
        "",
        "| Model | Retries | Passes added | Retry minutes |",
        "|---|---:|---:|---:|",
    ]
    for model, label in MODELS.items():
        subset = [a for a in retries if trials[a["id"]]["model"] == model]
        lines.append(
            f"| {label} | {len(subset)} | {successes(subset)} | {seconds(subset) / 60:.2f} |"
        )
    lines += [
        "",
        "## Trials that passed after a failed attempt",
        "",
        "| Trial | Outcomes in order | Total seconds |",
        "|---|---|---:|",
    ]
    for tid, t in sorted(trials.items()):
        if t["passed"] == "True" and t["first_pass"] == "False":
            lines.append(f"| {tid} | {t['outcomes']} | {float(t['spent_s']):.2f} |")
    failed = sum(
        Decimal(r["spent_s"]) for r in trials.values() if r["passed"] == "False"
    )
    lines += [
        "",
        *after_empty(trials, attempts),
        "## Two ways of counting the same time",
        "",
        f"Trials ending without a pass took {failed / 60:.2f} of {elapsed / 60:.2f} minutes ({100 * failed / elapsed:.1f}%). "
        "That includes their first attempts. Retry time counts the second and third attempts in both successful and unsuccessful trials. The two totals overlap.",
        "",
        "I used [attempt times](analysis/attempts.csv) from the previous verdict, or from the first request for attempt one. "
        "Each [trial](analysis/trials.csv) ends at the final verdict or timeout. Model loading, warmups and the later independent checks are outside these times.",
        "",
        "This is a post-hoc sum over repeated prompts on one host. It cannot predict how long the next retry will take or whether switching models would help.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    print(
        retry_report(Path(__file__).resolve().parents[1] / "results/e44b/analysis"),
        end="",
    )

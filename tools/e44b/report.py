"""Summarize matched live trials after replay. No aggregation of energy channels."""

import csv
import itertools
from collections import Counter
from statistics import median

from audit import require
from meter import write
from runtime import LANGS, PARAM
from tasks import TASKS

from .deployment import ORDER, SPEC


def csv_file(path, rows):
    with path.open("x", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=list(dict.fromkeys(k for row in rows for k in row)),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)


def span(values):
    xs = [x for x in values if x is not None]
    if not xs:
        return "—"
    return f"{median(xs):.3f} [{min(xs):.3f}–{max(xs):.3f}]"


def summary(group):
    outcomes = Counter(v for r in group for v in r["outcomes"].split("/"))
    return {
        "trials": len(group),
        "attempts": sum(r["attempts"] for r in group),
        "first": sum(r["first_pass"] for r in group),
        "passes": sum(r["passed"] for r in group),
        "confirmed": sum(r["confirmed"] for r in group),
        "failed_s": sum(r["spent_s"] for r in group if not r["passed"]),
        "all_s": sum(r["spent_s"] for r in group),
        "energy_windows": sum(not r["energy_error"] for r in group),
        "energy_rejections": dict(
            Counter(r["energy_error"] for r in group if r["energy_error"])
        ),
        "outcomes": dict(outcomes),
    }


def compare(left, right):
    if any(r["passed"] and not r["confirmed"] for r in left + right):
        return {"decision": "failed independent challenge"}
    if not all(r["passed"] for r in left + right):
        return {"decision": "insufficient coverage"}
    ratios = [a["pass_s"] / b["pass_s"] for a, b in zip(left, right, strict=True)]
    m = median(ratios)
    bar = 1 + SPEC["params"]["gap_ratio"]
    verdict = "unresolved"
    if max(ratios) < 1 and 1 / m > bar:
        verdict = "A faster"
    elif min(ratios) > 1 and m > bar:
        verdict = "B faster"
    return {
        "decision": verdict,
        "median_A_over_B": m,
        **dict(zip(map(str, PARAM["seeds"]), ratios, strict=True)),
    }


def tables(rows):
    index = {(r["model"], r["seed"], r["task"], r["lang"]): r for r in rows}
    keys = set(itertools.product(ORDER, PARAM["seeds"], TASKS, LANGS))
    require(
        len(rows) == len(index) and set(index) == keys,
        "missing, extra or duplicate trial",
    )
    require(
        all(r["passed"] or not r["confirmed"] for r in rows), "invalid confirmation"
    )
    cells, pairs = [], []
    for task, lang in itertools.product(TASKS, LANGS):
        groups = {}
        for model in ORDER:
            group = groups[model] = [
                index[model, s, task, lang] for s in PARAM["seeds"]
            ]
            s = summary(group)
            cells.append(
                {
                    "task": task,
                    "lang": lang,
                    "model": model,
                    **{
                        k: s[k]
                        for k in (
                            "first",
                            "passes",
                            "confirmed",
                            "attempts",
                            "failed_s",
                            "all_s",
                            "energy_windows",
                        )
                    },
                    **{
                        k: span(r[k] for r in group)
                        for k in ("response_s", "pass_s", "cpu_j", "gpu_j")
                    },
                }
            )
        for a, b in itertools.combinations(ORDER, 2):
            pairs.append(
                {
                    "task": task,
                    "lang": lang,
                    "A": a,
                    "B": b,
                    **compare(groups[a], groups[b]),
                }
            )
    return cells, pairs


def render(rows, attempts, out, sha):
    cells, pairs = tables(rows)
    require(len(attempts) == sum(r["attempts"] for r in rows), "attempt count")
    combined = summary(rows)
    by_model = {m: summary([r for r in rows if r["model"] == m]) for m in ORDER}
    qualified = all(c["passes"] >= SPEC["params"]["min_passes"] for c in cells)
    proposal = "consider broader replication" if qualified else "stop at case studies"
    if combined["confirmed"] != combined["passes"]:
        proposal = "stop comparison after failed independent challenge"
    doc = {
        "method": sha,
        "combined": combined,
        "models": by_model,
        "proposal": proposal,
        "cells_below_minimum": sum(
            c["passes"] < SPEC["params"]["min_passes"] for c in cells
        ),
    }
    out.mkdir()
    write(out / "summary.json", doc)
    csv_file(out / "trials.csv", rows)
    csv_file(out / "attempts.csv", attempts)
    csv_file(out / "cells.csv", cells)
    csv_file(out / "paired.csv", pairs)
    lines = [
        "# E44b · Corrected live coding-agent results",
        "",
        (
            f"Method `{sha}`. All {len(rows)} trial histories and Wattch captures replayed. "
            f"{combined['confirmed']} accepted submissions passed 1,000 additional cases apiece. "
            f"Proposal — {proposal}. {doc['cells_below_minimum']} groups fell below two passes in three."
        ),
        "",
        "## Including failed trials",
        "",
        "| Deployment | First try | By third | Confirmed | Attempts | Failed seconds | All seconds | Admitted energy windows |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for m, s in by_model.items():
        lines.append(
            f"| {m} | {s['first']}/{s['trials']} | {s['passes']}/{s['trials']} | {s['confirmed']} | {s['attempts']} | {s['failed_s']:.2f} | {s['all_s']:.2f} | {s['energy_windows']}/{s['trials']} |"
        )
    lines += [
        "",
        "## Time to a passing function",
        "",
        "Median seconds [minimum–maximum] among successful trials only. Both clocks start at the initial request and include prior failures. Receipt ends before testing the passing response. The verdict includes the final sandbox, build and test. A dash means no accepted answer.",
        "",
        "| Task | Language | Model | First | Passed | Receipt | Verdict | Failed seconds |",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ]
    for c in cells:
        lines.append(
            f"| {c['task']} | {c['lang']} | {c['model']} | {c['first']}/3 | {c['passes']}/3 | {c['response_s']} | {c['pass_s']} | {c['failed_s']:.2f} |"
        )
    lines += [
        "",
        "## Boundaries",
        "",
        "The [paired comparisons](paired.csv) use verdict times only for six passes across the matched triples. All three differences must agree and the median ratio must exceed 1.10. No comparison across different problems or nights is a speedup estimate.",
        "",
        "The [trial data](trials.csv) include separate host CPU and GPU estimates in joules with interval sensitivities, temperature and activity. Rejected windows leave missing values. Generation duration includes all output tokens, including any reasoning. The [attempts](attempts.csv) retain failures and timing. [Cell summaries](cells.csv) include energy from all admitted trials including failures.",
        "",
        "These are repeated prompts on one shared Mac. Different models, quantization details, tokenizers and reasoning modes limit attribution. A pass establishes agreement on the tested inputs. The server track stays stopped.",
    ]
    (out / "REPORT.md").write_text("\n".join(lines) + "\n")
    return doc

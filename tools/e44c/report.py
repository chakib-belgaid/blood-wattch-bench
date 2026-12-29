"""Functional outcomes first. Compare verdict time only within complete paired triples."""

import itertools
from collections import Counter
from statistics import median

from audit import require
from meter import write
from tasks import TASKS

from tools.e44b.report import compare, csv_file

from .deployment import ORDER
from .workload import LANGUAGES, SEEDS, agent_plan


def summary(group):
    accepted = [r for r in group if r["passed"]]
    confirmed = [r for r in accepted if r["confirmed"]]
    counted = [r for r in group if r["completion_tokens"] is not None]
    result = {
        "trials": len(group),
        "attempts": sum(r["attempts"] for r in group),
        "first": sum(r["first_pass"] for r in group),
        "passes": len(accepted),
        "confirmed": len(confirmed),
        "failed": len(group) - len(accepted),
        "empty_at_limit_attempts": sum(r["empty_at_limit"] for r in group),
        "trials_with_empty_at_limit": sum(r["empty_at_limit"] > 0 for r in group),
        "trials_with_token_counts": len(counted),
        "completion_tokens": sum(r["completion_tokens"] for r in counted)
        if counted
        else None,
        "failed_s": sum(r["spent_s"] for r in group if not r["passed"]),
        "accepted_s": sum(r["spent_s"] for r in accepted),
        "all_s": sum(r["spent_s"] for r in group),
    }
    # Preserve the denominator. Blank time fields mean zero confirmed answers.
    for field in ("pass_s", "response_s", "verdict_wait_s"):
        xs = [r[field] for r in confirmed]
        for op in (median, min, max):
            result[f"{field}_{op.__name__}"] = op(xs) if xs else None
    return result


def tables(rows):
    index = {(r["seed"], r["model"], r["task"], r["lang"]): r for r in rows}
    require(
        len(index) == len(rows) and set(index) == set(agent_plan()),
        "incomplete comparison",
    )
    for r in rows:
        require(
            (not r["confirmed"] or r["passed"])
            and (not r["first_pass"] or r["passed"])
            and (
                (
                    r["passed"]
                    and r["spent_s"] == r["pass_s"]
                    and 0 < r["response_s"] <= r["pass_s"]
                    and r["verdict_wait_s"] == r["pass_s"] - r["response_s"]
                )
                or (
                    not r["passed"]
                    and all(
                        r[k] is None for k in ("pass_s", "response_s", "verdict_wait_s")
                    )
                )
            ),
            "inconsistent outcome or invented time",
        )
    cells, languages, models = [], [], []
    for task in TASKS:
        blocks = {}
        for key, lang in itertools.product(ORDER, LANGUAGES):
            g = blocks[key, lang] = [index[seed, key, task, lang] for seed in SEEDS]
            cells.append({"task": task, "model": key, "lang": lang, **summary(g)})
        for key in ORDER:
            for a, b in itertools.combinations(LANGUAGES, 2):
                if a in {"blood", "rattle"}:
                    languages.append(
                        {
                            "task": task,
                            "model": key,
                            "A": a,
                            "B": b,
                            **compare(blocks[key, a], blocks[key, b]),
                        }
                    )
        for lang in LANGUAGES:
            for a, b in itertools.combinations(ORDER, 2):
                models.append(
                    {
                        "task": task,
                        "lang": lang,
                        "A": a,
                        "B": b,
                        **compare(blocks[a, lang], blocks[b, lang]),
                    }
                )
    return cells, languages, models


def adapter_pairs(rows):
    """Keep wins, losses and failures visible, including non-passing seeds."""
    data = {(r["model"], r["seed"], r["task"], r["lang"]): r for r in rows}
    pairs = []
    for task, lang, seed in itertools.product(TASKS, LANGUAGES, SEEDS):
        x, y = [data[k, seed, task, lang] for k in ("inkling", "thinkingless")]
        outcome = {
            (True, True): "both",
            (False, False): "neither",
            (True, False): "base only",
            (False, True): "adapter only",
        }[x["confirmed"], y["confirmed"]]
        row = {"task": task, "lang": lang, "seed": seed, "confirmed": outcome}
        for r in (x, y):
            for name in (
                "first_pass",
                "attempts",
                "spent_s",
                "response_s",
                "pass_s",
                "outcomes",
                "completion_tokens",
                "empty_at_limit",
            ):
                row[r["model"] + "_" + name] = r[name]
        pairs.append(row)
    return pairs


def render(rows, details, out, sha):
    cells, languages, models = tables(rows)
    matched = adapter_pairs(rows)
    require(len(details) == sum(r["attempts"] for r in rows), "attempt count")
    marginal = []
    for key in ORDER:
        for lang in LANGUAGES:
            group = [r for r in rows if r["model"] == key and r["lang"] == lang]
            marginal.append({"model": key, "lang": lang, **summary(group)})
    for name, result in (
        ("trials", rows),
        ("attempts", details),
        ("cells", cells),
        ("model-language", marginal),
        ("language-pairs", languages),
        ("model-pairs", models),
        ("thinkingless", matched),
    ):
        csv_file(out / (name + ".csv"), result)
    primary = [r for r in languages if (r["A"], r["B"]) == ("blood", "rattle")]
    result = {
        "method": sha,
        "matched_inkling": dict(Counter(p["confirmed"] for p in matched)),
        **summary(rows),
        "by_model": {
            key: summary([r for r in rows if r["model"] == key]) for key in ORDER
        },
        "by_language": {
            lang: summary([r for r in rows if r["lang"] == lang]) for lang in LANGUAGES
        },
        "by_task": {
            task: summary([r for r in rows if r["task"] == task]) for task in TASKS
        },
        "outcomes": dict(Counter(a["verdict"] for a in details)),
        "failed_challenges": [
            r["id"] for r in rows if r["passed"] and not r["confirmed"]
        ],
        "incomplete_groups": sum(r["confirmed"] < 2 for r in cells),
        "blood_vs_rattle": dict(Counter(r["decision"] for r in primary)),
        "scope": "case studies"
        if any(r["confirmed"] < 2 for r in cells)
        else "matched comparisons",
    }
    write(out / "summary.json", result)
    return result

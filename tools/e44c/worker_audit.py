"""Replay every scheduled FIFO operation against E44's independently saved C answers."""

import hashlib
import json
import tarfile
from statistics import median

import runtime
from audit import require

from tools.e44b.replay import pilot
from tools.e44b.report import csv_file

from . import ROOT
from .workload import LANGUAGES, SEEDS, hashed, worker_plan

REFERENCE_HASH = "f50e9ca4a1709d2686ef68528d3b7b5daa77fa4e663b3fc6b1db72d7f32fc7eb"


def archived_answers():
    with tarfile.open(ROOT / "results/e44/evidence/runtime.tar.gz") as archive:
        data = archive.extractfile("runtime/oracle.json").read()
    require(
        hashlib.sha256(data).hexdigest() == REFERENCE_HASH, "reference archive changed"
    )
    return json.loads(data)


def review(raw, build, cpus):
    require(raw["build"] == build, "worker build drift")
    require(raw["cpu"] == cpus, "worker placement changed")
    oracle = archived_answers()
    require(raw["reference"] == oracle, "Linux and Mac C references disagree")
    plan = worker_plan()
    require(len(raw["cells"]) == len(plan), "incomplete worker comparison")
    rows = []
    end = 0
    for (seed, case, lang), cell in zip(plan, raw["cells"], strict=True):
        name = f"{seed}-{case}-{lang}"
        require(
            cell["id"] == name and cell["correct"] is True,
            "worker identity or answer rejected",
        )
        require(
            cell["input_sha256"] == hashed(runtime.jobs(case, seed)),
            "different workload",
        )
        require(
            type(cell["start"]) is int and cell["start"] > end,
            "worker order or overlap",
        )
        result = pilot.validate_rows(cell["rows"], case, seed, oracle[f"{seed}-{case}"])
        end = cell["start"] + cell["rows"][-1][2]
        rows.append({"id": name, "seed": seed, "case": case, "lang": lang, **result})
    return rows


def tables(rows, out):
    index = {(r["seed"], r["case"], r["lang"]): r for r in rows}
    require(
        len(rows) == len(index) and set(index) == set(worker_plan()), "wrong worker set"
    )
    summary, pairs = [], []
    for case in runtime.CASES:
        for lang in LANGUAGES:
            if lang == "python" and case.startswith("long-"):
                continue
            group = [index[seed, case, lang] for seed in SEEDS]
            metrics = ["ms"]
            if case.startswith("queue"):
                metrics += ["jobs_s", "p95_ms"]
            cell = {"case": case, "lang": lang}
            for k in metrics:
                series = [r[k] for r in group]
                cell.update(
                    {
                        k: median(series),
                        k + "_min": min(series),
                        k + "_max": max(series),
                    }
                )
            summary.append(cell)
            for a in ("blood", "rattle"):
                if a == lang or (a == "rattle" and lang == "blood"):
                    continue
                prev = [index[seed, case, a]["ms"] for seed in SEEDS]
                v = pilot.compare(prev, [r["ms"] for r in group])
                pairs.append(
                    {
                        "case": case,
                        "A": a,
                        "B": lang,
                        **dict(zip(map(str, SEEDS), v["ratios"], strict=True)),
                        "median_A_over_B": v["median"],
                        "decision": v["result"],
                    }
                )
    queue = []
    for lang in LANGUAGES:
        for field in ("jobs_s", "p95_ms"):
            ratios = [
                index[s, "queue32", lang][field] / index[s, "queue1", lang][field]
                for s in SEEDS
            ]
            queue.append(
                {
                    "lang": lang,
                    "metric": field,
                    **dict(zip(map(str, SEEDS), ratios, strict=True)),
                    "median_32_over_1": median(ratios),
                }
            )
    for name, data in (
        ("runtime", rows),
        ("worker-summary", summary),
        ("worker-pairs", pairs),
        ("queue-ratios", queue),
    ):
        csv_file(out / (name + ".csv"), data)
    return summary, pairs, queue

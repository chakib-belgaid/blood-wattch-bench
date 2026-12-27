"""Audit E44 from preserved evidence. No inference, compilation or code execution."""

import argparse
import csv
import itertools
import math
import sys
from bisect import bisect_left
from collections import Counter
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/e44"))
import agent
import runtime
from audit import NS, Trace, load, require
from grader import extract, grade
from meter import MACMON_SHA, write
from protocol import fingerprint
from runtime import CASES, LANGS, PARAM
from tasks import TASKS, prompt, suite


def nearest(values, p):
    return sorted(values)[math.ceil(len(values) * p) - 1]


def compare(a, b):
    """Time ratio A/B in each matched block, symmetric on exchanging languages."""
    ratios = [x / y for x, y in zip(a, b, strict=True)]
    m = median(ratios)
    result = "unresolved"
    if len(ratios) == 3:
        if max(ratios) < 1 and 1 / m > 1 + PARAM["gap_ratio"]:
            result = "A faster"
        elif min(ratios) > 1 and m > 1 + PARAM["gap_ratio"]:
            result = "B faster"
    return {"ratios": ratios, "median": m, "result": result}


def validate_rows(rows, case, seed, expected):
    require(
        len(rows) == len(runtime.jobs(case, seed))
        and runtime.answers(rows) == expected,
        "wrong output",
    )
    depth = 32 if case == "queue32" else 1
    for i, (job, a, b, _) in enumerate(rows):
        require(job == i and 0 <= a < b, "bad job clock or id")
        if i:
            require(a >= rows[i - 1][1] and b >= rows[i - 1][2], "non-FIFO trace")
        if i >= depth:
            require(a >= rows[i - depth][2], "queue overflow")
    if depth > 1:
        require(rows[depth - 1][1] < rows[0][2], "queue never filled")
    elapsed = rows[-1][2]
    result = {"jobs": len(rows), "ms": elapsed / 1e6}
    if case.startswith("queue"):
        latencies = [(b - a) / 1e6 for _, a, b, _ in rows]
        result.update(
            jobs_s=len(rows) * NS / elapsed,
            p50_ms=median(latencies),
            p95_ms=nearest(latencies, 0.95),
            p99_ms=nearest(latencies, 0.99),
        )
    return result


def validate_trial(cell, seed, task, lang):
    attempts = cell["attempts"]
    require(
        0 < len(attempts) <= agent.CFG["attempts"]
        and cell["end"] == attempts[-1]["end"],
        "attempt budget or endpoint",
    )
    messages = [{"role": "user", "content": prompt(task, lang)}]
    last = cell["start"]
    totals = Counter()
    outcomes = []
    for i, a in enumerate(attempts):
        require(
            last <= a["issued"] < a["received"] <= a["end"], "non-monotone agent clock"
        )
        require(
            a["request"] == agent.request(messages, seed + i * 10000),
            "prompt, seed or sampling changed",
        )
        last = a["end"]
        totals["generation_ns"] += a["received"] - a["issued"]
        judge = a["judge"]
        verdict = judge["verdict"]
        outcomes.append(verdict)
        if verdict == "generation_timeout":
            require(i == len(attempts) - 1 and "reply" not in a, "timeout handling")
            break
        reply = a["reply"]
        agent.check_reply(reply)
        choice = reply["choices"][0]
        code = choice["message"]["content"]
        for k in ("prompt_tokens", "completion_tokens"):
            totals[k] += reply["usage"][k]
        for k in ("build_ns", "run_ns", "sandbox_ns"):
            totals[k] += judge[k]
        require(
            0
            <= judge["run_ns"] + judge["build_ns"]
            <= judge["sandbox_ns"]
            <= a["end"] - a["received"],
            "invalid stage duration",
        )
        if choice["finish_reason"] == "length":
            require(verdict == "length", "missing length stop")
        elif extract(code) is None:
            require(verdict == "format", "missing format rejection")
        else:
            require(
                grade(task, judge, suite(task)) == (verdict, judge["feedback"]),
                "test verdict changed",
            )
        if verdict == "pass":
            require(i + 1 == len(attempts), "continued after passing")
        messages.extend(
            [
                {"role": "assistant", "content": code},
                agent.fix_message(judge["feedback"]),
            ]
        )
    elapsed = (last - cell["start"]) / NS
    solved = outcomes[-1] == "pass" and elapsed <= agent.CFG["trial_timeout_s"]
    require(
        solved
        or len(attempts) == agent.CFG["attempts"]
        or elapsed >= agent.CFG["trial_timeout_s"]
        or outcomes[-1] == "generation_timeout",
        "early stop",
    )
    return {
        "passed": solved,
        "first_pass": solved and len(attempts) == 1,
        "attempts": len(attempts),
        "outcomes": "/".join(outcomes),
        "spent_s": elapsed,
        "pass_s": elapsed if solved else None,
        "generation_s": totals["generation_ns"] / NS,
        "build_s": totals["build_ns"] / NS,
        "run_s": totals["run_ns"] / NS,
        "sandbox_s": totals["sandbox_ns"] / NS,
        "prompt_tokens": totals["prompt_tokens"]
        if "generation_timeout" not in outcomes
        else None,
        "completion_tokens": totals["completion_tokens"]
        if "generation_timeout" not in outcomes
        else None,
    }


def window(trace, ids, start, end, late):
    energy = {"invalid": "overrun"} if late else trace.energy(ids, start, end)
    row = {"sensor_rows": len(ids), "energy_error": energy.get("invalid", "")}
    a, b = bisect_left(trace.times, start - NS), bisect_left(trace.times, start)
    if a < b:
        for channel in ("cpu", "gpu"):
            row["pre_" + channel + "_w"] = median(
                v[channel + "_power"] for v in trace.rows[a:b]
            )
    for key in ("full", "cpu_c_end", "gpu_c_end", "charging", "median_gpu_active"):
        row[key] = energy.get(key)
    for channel in ("cpu", "gpu"):
        for suffix, value in zip(
            ("_j", "_inner_j", "_outer_j"),
            energy.get(channel + "_j") or (None, None, None),
            strict=True,
        ):
            row[channel + suffix] = value
    return row


def replay(root, is_agent):
    require(load(root / "method.json")["sha256"] == fingerprint(), "source drift")
    require(load(root / "meter.json")["macmon_sha256"] == MACMON_SHA, "sampler binary")
    order = list(agent.plan() if is_agent else runtime.schedule())
    require(
        load(root / "schedule.json") == [list(v) for v in order], "changed schedule"
    )
    names = {f"{s}-{c}-{l}" for s, c, l in order}
    require(
        {p.stem for p in (root / "cells").glob("*.json")} == names
        and {p.name for p in (root / "runs").iterdir() if p.is_dir()} == names,
        "incomplete or extra cells",
    )
    if is_agent:
        server = load(root / "server.json")
        require(
            server["weights"] == agent.CFG["sha256"]
            and server["slots"] == 1
            and server["ctx"] == agent.CFG["context"],
            "deployment drift",
        )
        for r in load(root / "warm.json"):
            agent.check_reply(r)
    else:
        expected = load(root / "oracle.json")
        require(
            load(root / "bin/build.json")["versions"]["blood"].startswith(
                "blood 0.0.24 "
            ),
            "Blood version",
        )
    trace = Trace(root)
    previous = 0
    for seed, case, lang in order:
        name = f"{seed}-{case}-{lang}"
        cell = load(root / "cells" / (name + ".json"))
        tags = (
            agent.labels(seed, case, lang)
            if is_agent
            else {"language": lang, "case": case, "seed": str(seed)}
        )
        require(
            cell["labels"] == tags and previous < cell["start"],
            "cell identity or order",
        )
        ids = trace.verify(name, tags)
        a = cell["start"]
        if is_agent:
            row = validate_trial(cell, seed, case, lang)
            b = previous = cell["end"]
            late = False
        else:
            require(not cell["calibration"] and cell["correct"], "unscored cell")
            row = validate_rows(cell["rows"], case, seed, expected[f"{seed}-{case}"])
            slot = PARAM["long_slot_s" if case.startswith("long-") else "slot_s"] * NS
            b = a + slot
            previous = cell["wake"]
            require(
                slot == cell["slot_ns"] and previous >= max(b, a + cell["rows"][-1][2]),
                "wrong slot",
            )
            late = cell["rows"][-1][2] > slot or previous - b > 25_000_000
        row.update(window(trace, ids, a, b, late))
        if case.startswith("queue"):
            for channel in ("cpu", "gpu"):
                j = row[channel + "_j"]
                row[channel + "_mj_job"] = (
                    1000 * j / row["jobs"] if j is not None else None
                )
        yield {"id": name, "seed": seed, "case": case, "lang": lang, **row}


def save_csv(path, rows):
    with path.open("x", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=list(dict.fromkeys(k for row in rows for k in row)),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)


def fmt(values):
    data = [x for x in values if x is not None]
    if not data:
        return "—"
    return f"{median(data):,.3f} [{min(data):,.3f}–{max(data):,.3f}]"


def field(group, key):
    return fmt([r.get(key) for r in group])


def group_of(rows, case, lang):
    return sorted(
        (r for r in rows if r["case"] == case and r["lang"] == lang),
        key=lambda r: r["seed"],
    )


def paired(rows):
    for case in CASES:
        for a, b in itertools.combinations(LANGS, 2):
            left = group_of(rows, case, a)
            right = group_of(rows, case, b)
            if not left or not right:
                continue
            result = compare([r["ms"] for r in left], [r["ms"] for r in right])
            yield {
                "case": case,
                "A": a,
                "B": b,
                **dict(zip(PARAM["seeds"], result["ratios"], strict=True)),
                "median_A_over_B": result["median"],
                "decision": result["result"],
            }


def report(runtime_rows, agent_rows):
    lines = [
        "# E44 · Blood on Apple Silicon",
        "",
        "All ranges are observed minima and maxima around the median. Each row represents three paired blocks. A pass means all 200 cases matched. The test suite cannot establish general correctness.",
        "",
    ]
    if runtime_rows:
        lines.extend(
            [
                "## Warm fixed work",
                "",
                "| Case | Worker | Completion (ms) | Jobs/s | Queue p95 (ms) |",
                "|---|---|---:|---:|---:|",
            ]
        )
        for case in CASES:
            for lang in LANGS:
                g = group_of(runtime_rows, case, lang)
                if g:
                    lines.append(
                        f"| {case} | {lang} | {field(g, 'ms')} | {field(g, 'jobs_s')} | {field(g, 'p95_ms')} |"
                    )
        lines.extend(
            [
                "",
                "The two long controls omit CPython. Throughput and p95 include the shared broker and pipe. [Paired time ratios](paired.csv) use A divided by B. Call a direction only if all three pairs agree and the median slower/faster ratio exceeds 1.10.",
                "",
                "## Changing the credit limit",
                "",
                "| Worker | Throughput at 32 / 1 | p95 at 32 / 1 |",
                "|---|---:|---:|",
            ]
        )
        for lang in LANGS:
            lo, hi = (group_of(runtime_rows, c, lang) for c in ("queue1", "queue32"))
            ratios = [
                fmt([b[k] / a[k] for a, b in zip(lo, hi, strict=True)])
                for k in ("jobs_s", "p95_ms")
            ]
            lines.append(f"| {lang} | {ratios[0]} | {ratios[1]} |")
    if agent_rows:
        passed = sum(r["passed"] for r in agent_rows)
        lines.extend(
            [
                "",
                "## Time to first accepted function",
                "",
                f"{passed}/{len(agent_rows)} solved. Times to pass include failed attempts, compilation and testing. Conditional medians omit unsolved trials. Time spent and attempt counts include them.",
                "",
                "| Task | Language | First try | By third | Time to pass (s) | Time spent (s) | Attempts total |",
                "|---|---|---:|---:|---:|---:|---:|",
            ]
        )
        misses = []
        for case in TASKS:
            for lang in LANGS:
                g = group_of(agent_rows, case, lang)
                wins = sum(r["passed"] for r in g)
                if wins < PARAM["min_agent_passes"]:
                    misses.append(f"{case}/{lang}")
                lines.append(
                    f"| {case} | {lang} | {sum(r['first_pass'] for r in g)}/3 | {wins}/3 | {field(g, 'pass_s')} | {field(g, 'spent_s')} | {sum(r['attempts'] for r in g)} |"
                )
        lines.extend(
            [
                "",
                "**Proposed decision.** "
                + (
                    "Stop the five-way agent claim. Below two passes in three for "
                    + ", ".join(misses)
                    + "."
                    if misses
                    else "The two-of-three threshold held for all cells. A larger local replication is eligible. No server request."
                ),
                "",
                "[Trial costs and verdicts](agent.csv) include prompt and output tokens as reported by llama.cpp. Cold compilation and fresh container setup are part of the task. The first request uses a warm model with prompt reuse disabled.",
            ]
        )
    lines.extend(
        [
            "",
            "## Gross host estimates",
            "",
            "CPU and GPU remain separate. Runtime slots include the unused tail at fixed work. Agent windows are variable-length attempts through the final verdict and cannot establish energy efficiency. No background subtraction. Missing values are excluded only from the affected metric. The CSV files include full-interval and outer-interval sensitivity estimates.",
            "",
            "| Stage | Case | Language | CPU windows | CPU J | GPU J | CPU mJ/job |",
            "|---|---|---|---:|---:|---:|---:|",
        ]
    )
    for stage, rows, cases in [
        ("runtime", runtime_rows, CASES),
        ("agent", agent_rows, TASKS),
    ]:
        for case in cases:
            for lang in LANGS:
                g = group_of(rows, case, lang)
                if g:
                    lines.append(
                        f"| {stage} | {case} | {lang} | {sum(r['cpu_j'] is not None for r in g)}/3 | {field(g, 'cpu_j')} | {field(g, 'gpu_j')} | {field(g, 'cpu_mj_job')} |"
                    )
    lines.append("")
    for stage, rows in [("runtime", runtime_rows), ("agent", agent_rows)]:
        if rows:
            issues = Counter(r["energy_error"] or "admitted" for r in rows)
            lines.append(
                f"* {stage} has {len(rows)} checked MCP windows. Energy counts are {dict(issues)}. End CPU temperature in °C was {field(rows, 'cpu_c_end')}. Pre-window CPU power in W was {field(rows, 'pre_cpu_w')}."
            )
    lines.extend(
        [
            "",
            "This is a single shared Mac. Background load, host power management, clock alignment and model familiarity can all affect these observations. No attribution to a process or to a language as a whole.",
        ]
    )
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--stage", choices=["agent", "runtime", "both"], default="both")
    args = parser.parse_args()
    rows = {}
    for k in ("runtime", "agent"):
        rows[k] = (
            list(replay(args.data / k, k == "agent"))
            if args.stage in ("both", k)
            else []
        )
    args.out.mkdir()
    for k, items in rows.items():
        if items:
            save_csv(args.out / (k + ".csv"), items)
    if rows["runtime"]:
        save_csv(args.out / "paired.csv", list(paired(rows["runtime"])))
    text = report(rows["runtime"], rows["agent"])
    (args.out / "REPORT.md").write_text(text)
    write(
        args.out / "summary.json",
        {
            "method": fingerprint(),
            "counts": {k: len(v) for k, v in rows.items()},
            "agent_passes": sum(r["passed"] for r in rows["agent"]),
        },
    )
    print(text)


if __name__ == "__main__":
    main()

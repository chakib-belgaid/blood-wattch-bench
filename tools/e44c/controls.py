"""Unscored controls. Run only on a fresh isolated judge, never on a host."""

import argparse
from pathlib import Path

from audit import require
from meter import write
from tasks import suite

from tests.test_e44_agent import CORRECT
from tools.e44b.replay import challenge
from tools.e44b.source import FENCE

from .judge import evaluate, invoke, payload
from .workload import LANGUAGES, RATTLE_CARD, extract, hashed

# No solution appears in a scored prompt. Test every Rattle scaffold against
# both oracles before asking a model for any answer.
RATTLE = {
    "backlog": """fn solve(xs: &[u64]) -> u64 {
    let mut q = 0u64;
    let mut total = 0u64;
    let mut i = 0usize;
    while i < xs.len() {
        q += xs[i];
        q -= q.min(xs[i + 1]);
        q = q.min(17);
        total += q;
        i += 2;
    }
    total
}""",
    "union": """fn solve(xs: &[u64]) -> u64 {
    let mut seen = [false; 200];
    let mut i = 0usize;
    let mut total = 0u64;
    while i < xs.len() {
        let mut t = xs[i] as usize;
        while t < xs[i + 1] as usize {
            if !seen[t] {
                total += 1;
                seen[t] = true;
            }
            t += 1;
        }
        i += 2;
    }
    total
}""",
    "retry": """fn solve(xs: &[u64]) -> u64 {
    let n = xs.len() / 2;
    let mut ready = [0u64; 48];
    let mut fails = [0u64; 48];
    let mut delay = [1u64; 48];
    for i in 0..n {
        ready[i] = xs[i * 2];
        fails[i] = xs[i * 2 + 1];
    }
    let mut score = 0u64;
    let mut clock = 0u64;
    let mut done = 0usize;
    while done < n {
        let mut best = 0usize;
        for i in 1..n {
            if ready[i] < ready[best] { best = i; }
        }
        clock = clock.max(ready[best]) + 1;
        if fails[best] == 0 {
            ready[best] = 1000000;
            done += 1;
            score += (best as u64 + 1) * clock;
        } else {
            fails[best] -= 1;
            ready[best] = clock + delay[best];
            delay[best] *= 2;
        }
    }
    score
}""",
}


def run(target, with_rattle=True):
    records = {"target": target, "probe": invoke(target, {"probe": True}), "checks": []}

    def check(lang, src, want, task="backlog"):
        text = f"{FENCE}{lang}\n{src}\n{FENCE}"
        require(extract(text) == src, "parser control")
        result = evaluate(target, lang, task, text)
        print(lang, task, want, result["verdict"], flush=True)
        require(
            result["verdict"] == want,
            f"{lang} {task} control failed {str(result)[:1400]}",
        )
        records["checks"].append(
            {
                "lang": lang,
                "task": task,
                "source": src,
                "expected": want,
                "observed": result,
            }
        )
        return result

    for lang in LANGUAGES:
        if lang == "rattle" and not with_rattle:
            continue
        src = RATTLE["backlog"] if lang == "rattle" else CORRECT[lang]
        check(lang, src, "pass")
        check(lang, src.replace("17", "14"), "public")
        if lang in {"rust", "rattle", "cpp", "blood"}:
            broken = check(lang, "fn broken(", "compile")
            require(
                broken["status"] != "timeout" and broken["diagnostic"],
                "compiler control timed out",
            )
    bad = check("python", "def solve(xs):\n    while True: pass", "execution")
    require(bad["status"] == "timeout", "wrong timeout diagnosis")
    check("js", "function solve(xs) { throw new Error(); }", "execution")
    if with_rattle:
        answer = RATTLE_CARD.split("Example:\n")[1].replace("fn sum(", "fn solve(")
        test = invoke(target, payload("rattle", answer, [[], [5, 7], [20, 5, 0, 9]]))
        require(test.get("output") == "0\n12\n34\n", str(test)[:1200])
        records["syntax_card"] = test
        records["challenge"] = {}
        for task, src in RATTLE.items():
            if task != "backlog":
                check("rattle", src, "pass", task)
            cases = challenge.challenge(task)
            require(
                not (set(map(tuple, cases)) & set(map(tuple, suite(task)))),
                "overlapping cases",
            )
            expected = [str(challenge.alternate(task, x)) for x in cases]
            result = invoke(target, payload("rattle", src, cases))
            require(
                result.get("output", "").splitlines() == expected, str(result)[:1000]
            )
            records["challenge"][task] = {
                "cases": len(cases),
                "output_sha256": hashed(expected),
            }
    return records


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("target")
    p.add_argument("out", type=Path)
    p.add_argument("--baseline-only", action="store_true")
    args = p.parse_args()
    write(args.out, run(args.target, not args.baseline_only))

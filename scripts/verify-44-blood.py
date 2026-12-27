"""Fresh, independent challenge cases. Never run model code on the host."""

import argparse
import hashlib
import itertools
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/e44"))
from agent import plan
from audit import load, require
from grader import extract, image_id, sandbox
from meter import write
from protocol import check_hold, fingerprint
from tasks import TASKS, suite


def alternate(task, xs):
    pairs = list(zip(xs[::2], xs[1::2], strict=True))
    if task == "backlog":
        items = []
        score = 0
        for arrivals, service in pairs:
            items.extend([1] * arrivals)
            items = items[service : service + 17]
            score += len(items)
        return score
    if task == "union":
        score = last = 0
        for a, b in sorted(pairs):
            score += max(0, b - max(a, last))
            last = max(last, b)
        return score
    require(task == "retry", "unknown task")
    todo = {i: (a, k, 1) for i, (a, k) in enumerate(pairs)}
    score = t = 0
    while todo:
        ready = [(a, i) for i, (a, _, _) in todo.items() if a <= t]
        t += 1
        if not ready:
            continue
        _, i = min(ready)
        _, k, delay = todo.pop(i)
        if k:
            todo[i] = (t + delay, k - 1, 2 * delay)
        else:
            score += t * (i + 1)
    return score


def challenge(task):
    """Mix small exhaustive pairs with tie-heavy or near-boundary long inputs."""
    seen = {tuple(xs) for xs in suite(task)}
    rng = random.Random("e44/confirm/v1/" + task)
    edges = {
        "backlog": [
            (i, j) for i in [0, 1, 16, 17, 18, 33, 50] for j in [0, 1, 16, 17, 18, 50]
        ],
        "union": [
            (i, j)
            for i in [0, 1, 2, 3, 4, 5, 199, 200]
            for j in [0, 1, 2, 3, 4, 5, 199, 200]
            if i <= j
        ],
        "retry": [(i, j) for i in [0, 1, 2, 3, 4, 5, 20] for j in range(5)],
    }[task]
    candidates = list(itertools.product(edges, repeat=2))
    rng.shuffle(candidates)
    cases = []
    while len(cases) < 1000:
        if len(cases) < 500:
            pairs = candidates.pop()
        else:
            pairs = rng.choices(edges, k=rng.choice([3, 5, 10, 20, 47, 48]))
        xs = tuple(itertools.chain.from_iterable(pairs))
        if xs not in seen:
            cases.append(list(xs))
            seen.add(xs)
    return cases


def passing_sources(root):
    require(load(root / "method.json")["sha256"] == fingerprint(), "source drift")
    require(
        load(root / "schedule.json") == [list(v) for v in plan()], "agent plan mismatch"
    )
    for seed, task, lang in plan():
        name = f"{seed}-{task}-{lang}"
        cell = load(root / "cells" / (name + ".json"))
        attempt = cell["attempts"][-1]
        if attempt["judge"]["verdict"] == "pass":
            code = extract(attempt["reply"]["choices"][0]["message"]["content"])
            require(code is not None, "missing source")
            yield name, task, lang, code


def verify(root, out, replay=False):
    image = load(root / "server.json")["image"]
    if not replay:
        check_hold()
        require(image == image_id(), "judge image changed")
        out.mkdir()
    tests = {task: challenge(task) for task in TASKS}
    expected = {
        task: [str(alternate(task, x)) for x in cases] for task, cases in tests.items()
    }
    checked = passed = 0
    for name, task, lang, code in passing_sources(root):
        path = out / (name + ".json")
        sha = hashlib.sha256(code.encode()).hexdigest()
        if replay:
            doc = load(path)
            require(
                doc["sha256"] == sha and doc["image"] == image,
                "challenge source or deployment drift",
            )
            result = doc["result"]
        else:
            result = sandbox(image, lang, code, tests[task])
            write(path, {"sha256": sha, "image": image, "result": result})
        ok = (
            result["stage"] == "output"
            and result["status"] == 0
            and result["output"].splitlines() == expected[task]
        )
        print(name, "confirmed" if ok else "FAILED", flush=True)
        passed += ok
        checked += 1
    require(len(list(out.glob("*.json"))) == checked, "challenge coverage")
    print(
        f"{passed}/{checked} first passing submissions confirmed on 1000 additional inputs each"
    )
    require(checked == passed, "a first-pass result failed independent verification")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("agent", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument(
        "--replay",
        action="store_true",
        help="verify saved responses without running Docker",
    )
    args = p.parse_args()
    verify(args.agent, args.out, args.replay)

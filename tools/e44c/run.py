"""Sequential model sessions. Judge transport is inside the user wait clock."""

import argparse
import time
from datetime import datetime
from pathlib import Path

from audit import load, require
from meter import meter, write

from . import PREFLIGHT, ROOT, judge, plan, trial
from . import deployment as llm
from .workload import groups, order


def warm(key, endpoint, root, target):
    write(
        root / "server.json",
        {**plan.server(key, target), "adapters": llm.adapters(key, endpoint)},
    )
    rows = []
    for seed in (100, 101):
        request = llm.warm_request(key, seed)
        rows.append({"request": request, "reply": llm.generate(endpoint, key, request)})
    write(root / "warm.json", rows)
    llm.validate_warm(key, rows)


def block(root, folder, seed, key):
    plan.active()
    receipt = plan.frozen()
    target = receipt["target"]
    host = plan.client()
    require(host == load(PREFLIGHT / "client.json"), "client changed")
    judge.invoke(target, {"probe": True})
    model = llm.weights(key, folder)
    root.mkdir()
    (root / "cells").mkdir()
    write(root / "method.json", {"sha256": receipt["sha256"]})
    write(root / "host.json", host)
    schedule = list(order(seed, agent=True))
    write(root / "schedule.json", schedule)
    write(
        root / "start.json",
        {"time": datetime.now().astimezone().isoformat(), "seed": seed, "model": key},
    )
    with llm.serve(key, model, root / "server.log") as endpoint:
        warm(key, endpoint, root, target)
        with meter(root) as m:
            for task, lang in schedule:
                plan.active()
                name = f"{seed}-{key}-{task}-{lang}"
                tags = trial.labels(key, seed, task, lang)
                time.sleep(llm.SPEC["params"]["cooldown_s"])
                with m.capture(name, tags):
                    cell = trial.episode(
                        endpoint,
                        target,
                        key,
                        seed,
                        task,
                        lang,
                        root / "infrastructure-failure.json",
                    )
                write(root / "cells" / (name + ".json"), cell)
                result = trial.replay(cell, target, key, seed, task, lang)
                print(name, result["outcomes"], round(result["spent_s"], 3), flush=True)
    require(
        load(root / "meter.json") == load(PREFLIGHT / "meter.json"),
        "different MCP identity",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--weights", type=Path, default=ROOT / "out/e44b/weights")
    args = parser.parse_args()
    plan.active()
    receipt = plan.frozen()
    require(
        load(PREFLIGHT / "workers-validated.json")["method"] == receipt["sha256"],
        "workers not yet audited",
    )
    args.out.mkdir()
    for seed, key in groups():
        directory = args.out / f"{seed}-{key}"
        directory.mkdir()
        print("starting", directory.name, flush=True)
        block(directory / "agent", args.weights, seed, key)
    print("All measured windows closed.", flush=True)


if __name__ == "__main__":
    main()

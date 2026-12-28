"""Single local queue consumer. No job scheduling or elevated testbed execution."""

import argparse
import time
from datetime import datetime
from pathlib import Path

from audit import load, require
from meter import meter, write

from . import ROOT, trial
from .deployment import SPEC, serve, warm, weights
from .plan import RECEIPT, check_time_and_queue, frozen, groups, host, schedule


def block(root, folder, seed, key):
    check_time_and_queue()
    receipt = frozen()
    machine = host()
    require(machine == load(RECEIPT.with_name("host.json")), "changed host")
    path = weights(key, folder)
    root.mkdir()
    (root / "cells").mkdir()
    write(root / "method.json", receipt)
    write(root / "host.json", machine)
    write(root / "schedule.json", schedule(seed))
    write(
        root / "start.json",
        {"time": datetime.now().astimezone().isoformat(), "seed": seed, "model": key},
    )
    with serve(key, path, root / "server.log") as endpoint:
        warm(key, endpoint, root)
        with meter(root) as m:
            for _, task, lang in schedule(seed):
                check_time_and_queue()
                name = f"{seed}-{key}-{task}-{lang}"
                tags = trial.labels(key, seed, task, lang)
                time.sleep(SPEC["params"]["cooldown_s"])
                with m.capture(name, tags):
                    episode = trial.episode(
                        endpoint, SPEC["image"], key, seed, task, lang
                    )
                cell = {"labels": tags, **episode}
                write(root / "cells" / (name + ".json"), cell)
                result = trial.replay(cell, key, seed, task, lang)
                print(
                    key,
                    name,
                    result["outcomes"],
                    round(result["spent_s"], 3),
                    flush=True,
                )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--weights", type=Path, default=ROOT / "out/e44b/weights")
    args = parser.parse_args()
    check_time_and_queue()
    frozen()
    args.out.mkdir()
    for seed, key in groups():
        directory = args.out / f"{seed}-{key}"
        directory.mkdir()
        print("starting", directory.name, flush=True)
        block(directory / "agent", args.weights, seed, key)
    print("All measured windows closed.", flush=True)


if __name__ == "__main__":
    main()

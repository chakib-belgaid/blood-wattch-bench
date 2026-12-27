"""Recompute the archived worker answers using a fresh C build. No model code."""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/e44"))
from runtime import CASES, PARAM, SRC, jobs, prepare


def check(replay):
    expected = json.loads((replay / "data/runtime/oracle.json").read_text())
    answers = 0
    with tempfile.TemporaryDirectory() as work:
        bins = Path(work)
        subprocess.run(
            [
                "cc",
                "-std=c17",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-O2",
                str(SRC / "oracle.c"),
                "-o",
                str(bins / "oracle"),
            ],
            check=True,
        )
        for seed in PARAM["seeds"]:
            for case in CASES:
                name = f"{seed}-{case}"
                actual = prepare(bins, jobs(case, seed))
                if actual != expected.pop(name):
                    raise ValueError(f"C reference disagrees for {name}")
                answers += len(actual)
    if expected:
        raise ValueError("unexpected workload in reference table")
    return answers


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("replay", type=Path, help="directory produced by replay.py")
    print(f"{check(p.parse_args().replay):,} archived answers match a fresh C build.")

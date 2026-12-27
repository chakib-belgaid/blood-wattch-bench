"""Reproduce the published tables using only Python, without executing submissions."""

import argparse
import subprocess as sp
import sys
from pathlib import Path

from agent_times import report
from e44_evidence import STAGES, unpack

SCRIPTS = Path(__file__).resolve().parent
RESULTS = SCRIPTS.parent / "results/e44"


def run(name, *args):
    return sp.check_output([sys.executable, "-B", SCRIPTS / name, *args])


def compare(out, folder):
    def files(path):
        return {p.name: p.read_bytes() for p in path.iterdir() if p.is_file()}

    if files(out / folder) != files(RESULTS / folder):
        raise ValueError(f"{folder} differs from archived reports")


def main(out):
    out.mkdir(parents=True)
    data = out / "data"
    for stage in STAGES:
        unpack(RESULTS / "evidence", data, stage)
    run("analyze-44-blood.py", data, out / "analysis")
    compare(out, "analysis")
    for script, folder, log in [
        ("verify-44-blood.py", data / "verification", "verification.txt"),
        ("e44_parser.py", RESULTS / "parser", "parser-audit.txt"),
    ]:
        raw = run(script, data / "agent", folder, "--replay")
        if raw != (RESULTS / log).read_bytes():
            raise ValueError(f"{log} differs")
        (out / log).write_bytes(raw)
        print(raw.decode().splitlines()[-1])
    run("e44_summary.py", data, RESULTS / "parser", out / "diagnostic")
    compare(out, "diagnostic")
    times = out / "agent-times.md"
    times.write_text(report(out))
    if times.read_bytes() != (RESULTS / times.name).read_bytes():
        raise ValueError("agent timing supplement differs")
    print("All measured and diagnostic reports match byte for byte.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path, help="new output directory")
    main(p.parse_args().out)

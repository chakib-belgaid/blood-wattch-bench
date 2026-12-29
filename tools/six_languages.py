"""Rebuild the six-language tables from the public export. Runs no model or submission."""

import argparse
import tempfile
from pathlib import Path
from unittest.mock import patch

from tools.e44c import HERE, LAB, PREFLIGHT, ROOT, plan, replay, report
from tools.e44c.workload import hashed

# isort: split
# The E44c package sets up the import path of the original experiment.
from audit import load, require
from meter import digest

RESULTS = PREFLIGHT.parent
LEDGER = RESULTS / "public-export.json"


def check_inputs(receipt, ledger, root=ROOT):
    """Every input frozen before scoring is here unchanged or named in the ledger."""
    require(
        receipt["sha256"]
        == hashed({k: v for k, v in receipt.items() if k != "sha256"}),
        "invalid receipt",
    )
    expected = dict(receipt["inputs"])
    require(expected.pop("prior") == plan.prior.frozen()["sha256"], "E44b changed")
    changed, withheld = (ledger["method_inputs"][k] for k in ("changed", "withheld"))
    require(not changed.keys() & withheld.keys(), "ambiguous export")
    for name, item in {**changed, **withheld}.items():
        require(expected.pop(name) == item["original_sha256"], f"ledger {name}")
        require((root / name).is_file() == (name in changed), f"export {name}")
    receipts = ledger["receipts"]
    require(
        set(receipts)
        == {
            "results/e44c/preflight/worker-run.json",
            "results/e44c/preflight/workers-validated.json",
        },
        "unexpected worker receipts",
    )
    for name, item in {**changed, **receipts}.items():
        require(digest(root / name) == item["public_sha256"], f"changed export {name}")
    for name, sha in expected.items():
        require(digest(root / name) == sha, f"changed input {name}")
    for folder in (HERE, LAB):
        prefix = folder.relative_to(ROOT).as_posix()
        found = {
            f"{prefix}/{p.name}"
            for p in (root / prefix).iterdir()
            if p.is_file() and not p.name.startswith(".")
        }
        require(found <= expected.keys() | changed.keys(), f"unlisted file in {prefix}")


def receipt():
    record = load(plan.RECEIPT)
    check_inputs(record, load(LEDGER))
    # Repeat the checks made before scoring: controls, schedules, prompts and cases.
    with patch.object(plan, "active_files", return_value=record["inputs"]):
        again = plan.freeze()
    require(hashed(again) == hashed(record), "different method")
    return record


def main(out):
    record = receipt()
    out.mkdir(parents=True)
    evidence = RESULTS / "evidence"
    replay.workers(evidence / "workers.json.gz", record, out)
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp) / "data"
        replay.transfer(evidence / "agents", data, False)
        rows, details = replay.agents(data, record, False)
    result = report.render(rows, details, out, record["sha256"])
    print(result["confirmed"], "of", result["trials"], "trials confirmed")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path, help="new directory for the tables")
    main(p.parse_args().out)

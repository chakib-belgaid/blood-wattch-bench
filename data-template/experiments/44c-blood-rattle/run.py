"""One network-quiet Wattch Lab repeat, solely for prebuilt trusted workers."""

import hashlib
import json
import os
import subprocess as sp
from pathlib import Path

BASE = Path("/mnt/e44c")
HERE = Path(__file__).resolve().parent


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def validate(raw, expected):
    if (
        len(raw["cells"]) != expected
        or len({c["id"] for c in raw["cells"]}) != expected
    ):
        raise ValueError("incomplete worker comparison")
    return {
        "trials": expected,
        "mismatches": [c["id"] for c in raw["cells"] if c["correct"] is not True],
    }


def main():
    out = Path(os.environ["WATTCH_OUT"])
    params = json.loads(os.environ["WATTCH_PARAMS"])
    sealed = json.loads((HERE / "manifest.json").read_text())
    if (params["broker_cpu"], params["worker_cpu"]) != (0, 2):
        raise ValueError("unexpected cpu selection")
    if sha(HERE / "manifest.json") != (BASE / "sealed").read_text().strip():
        raise ValueError("different judge or worker manifest")
    for name, expected in sealed.items():
        path = BASE / name
        if not path.resolve().is_relative_to(BASE) or sha(path) != expected:
            raise ValueError(f"changed input {name}")
    cmd = [
        BASE / "runc",
        "--root",
        "/run/e44c-runc",
        "run",
        "--bundle",
        BASE / "capture",
        "e44c-capture",
    ]
    with (out / "workers.json").open("xb") as f:
        sp.run(cmd, stdout=f, check=True, timeout=1700)
    raw = json.loads((out / "workers.json").read_bytes())
    summary = validate(raw, params["trials"])
    summary["manifest_sha256"] = sha(HERE / "manifest.json")
    with (out / "summary.json").open("x") as f:
        json.dump(summary, f, sort_keys=True, indent=2)
    if summary["mismatches"]:
        raise SystemExit("output mismatch, preserve for inspection")


if __name__ == "__main__":
    main()

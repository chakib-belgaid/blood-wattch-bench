"""Portable registration and the local coordinator's hold check."""

import hashlib
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent


def fingerprint():
    digest = hashlib.sha256()
    for root, dirs, files in os.walk(HERE):
        dirs[:] = sorted(
            d for d in dirs if not d.startswith(".") and d != "__pycache__"
        )
        for name in sorted(
            f for f in files if not f.startswith(".") and not f.endswith(".pyc")
        ):
            path = Path(root) / name
            digest.update(path.relative_to(HERE).as_posix().encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def check_hold():
    path = HERE.parents[1] / "experiments_queue.jsonl"
    if path.exists():
        entries = [
            json.loads(line) for line in path.read_text().splitlines() if line.strip()
        ]
        entry = next(e for e in entries if e["id"] == "exp44")
        if entry["status"] == "blocked":
            raise RuntimeError(entry["result"])


if __name__ == "__main__":
    print(fingerprint())

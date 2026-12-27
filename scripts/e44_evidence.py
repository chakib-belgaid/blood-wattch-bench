"""Pack or read portable E44 evidence. Excludes executables, server logs and caches."""

import argparse
import hashlib
import json
import tarfile
from pathlib import Path

STAGES = ("runtime", "agent", "verification")


def allowed(name):
    parts = Path(name).parts
    if len(parts) < 2 or any(p in ("", ".", "..") or p.startswith(".") for p in parts):
        return False
    if parts[0] not in STAGES:
        return False
    if parts[1] == "bin":
        return parts == ("runtime", "bin", "build.json")
    return Path(name).suffix in {".json", ".jsonl", ".wch"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pack(folder, dest, stage):
    root = folder / stage
    result = {}
    if not root.is_dir():
        raise FileNotFoundError(root)
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(dest / (stage + ".tar.gz"), "x:gz") as archive:
        for path in sorted(root.rglob("*")):
            name = path.relative_to(folder).as_posix()
            if not path.is_file() or not allowed(name):
                continue
            if path.is_symlink():
                raise ValueError("unexpected link")
            data = path.read_bytes()
            if any(
                k in data
                for k in (
                    b"/Users/",
                    b"/private/",
                    b"/home/",
                    b"Bearer ",
                    b"LLAMA_API_KEY",
                    b"ghp_",
                    b"-----BEGIN PRIVATE KEY",
                )
            ):
                raise ValueError("review " + name)
            result[name] = sha(data)
            info = tarfile.TarInfo(name)
            info.size = len(data)
            with path.open("rb") as f:
                archive.addfile(info, f)
    with (dest / (stage + ".sha256.json")).open("x") as f:
        json.dump(result, f, indent=2, sort_keys=True)
        f.write("\n")
    print(stage, len(result), "files")


def unpack(folder, dest, stage):
    hashes = json.loads((folder / (stage + ".sha256.json")).read_bytes())
    dest.mkdir(parents=True, exist_ok=True)
    if (dest / stage).exists():
        raise FileExistsError(dest / stage)
    with tarfile.open(folder / (stage + ".tar.gz"), "r:gz") as archive:
        for member in archive:
            name = member.name
            if not (
                allowed(name)
                and name.startswith(stage + "/")
                and member.isfile()
                and name in hashes
                and member.size < 128 * 1024**2
            ):
                raise ValueError("unexpected archive member")
            data = archive.extractfile(member).read()
            if sha(data) != hashes.pop(name):
                raise ValueError("changed evidence " + name)
            path = dest / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as f:
                f.write(data)
    if hashes:
        raise ValueError("incomplete archive")
    print(stage, "verified")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("pack", "unpack"))
    p.add_argument("source", type=Path)
    p.add_argument("destination", type=Path)
    p.add_argument("--stage", choices=STAGES)
    args = p.parse_args()
    for stage in (args.stage,) if args.stage else STAGES:
        (pack if args.action == "pack" else unpack)(
            args.source, args.destination, stage
        )

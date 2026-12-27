"""Install the measured releases in a local directory, without modifying shell profiles."""

import argparse
import os
import platform
import subprocess as sp
import tarfile
import tomllib
from pathlib import Path

from audit import require
from meter import MACMON_SHA, digest
from protocol import HERE, check_hold

BLOOD = "https://github.com/anomalyco/blood/releases/download/v0.0.24/blood-0.0.24-"
MACMON = "https://github.com/vladkens/macmon/releases/download/v0.12.3/macmon-v0.12.3-aarch64-apple-darwin.tar.gz"


def download(url, dest, sha):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        part = dest.with_suffix(dest.suffix + ".part")
        sp.run(["curl", "-fL", "--retry", "4", "-C", "-", "-o", part, url], check=True)
        require(digest(part) == sha, f"digest mismatch {part}")
        part.rename(dest)
    else:
        require(digest(dest) == sha, f"digest mismatch {dest}")


def extract(archive, dest):
    if not dest.exists():
        dest.mkdir()
        with tarfile.open(archive) as f:
            f.extractall(dest, filter="data")


def install(root, model):
    check_hold()
    require(
        (platform.system(), platform.machine()) == ("Darwin", "arm64"),
        "measurement setup is for Apple Silicon",
    )
    download(
        BLOOD + "macos-arm64.tar.gz",
        root / "blood.tar.gz",
        "092cfc0b1a1b47b59e237d0ccf419a0c39ccc57e2f88b348fea947490574fac7",
    )
    extract(root / "blood.tar.gz", root / "blood-dist")
    require(
        (root / "blood-dist/std-store/sysroot.k2").is_file(), "missing Blood std-store"
    )
    download(
        MACMON,
        root / "macmon.tar.gz",
        "257eb11b388e0c94a62c70951c38cb083b81290deec6ebc3ea4aa103bd1ea94c",
    )
    extract(root / "macmon.tar.gz", root / "sensor")
    require(digest(root / "sensor/macmon") == MACMON_SHA, "sampler binary")
    env = {**os.environ, "CARGO_TARGET_DIR": str(root / "target")}
    sp.run(
        [
            "cargo",
            "build",
            "--locked",
            "--release",
            "--manifest-path",
            HERE / "bridge/Cargo.toml",
        ],
        env=env,
        check=True,
    )
    sp.run(
        [
            "cargo",
            "install",
            "--locked",
            "wattch-mcp",
            "--version",
            "0.6.2",
            "--root",
            root / "binroot",
        ],
        check=True,
    )
    if model:
        download(
            BLOOD + "linux-arm64.tar.gz",
            root / "docker/blood-linux.tar.gz",
            "668b100fa33ad18a6ecd06977bf758c0c24eccdcdf2ea8f813d37d83c7f483d9",
        )
        sp.run(
            [
                "docker",
                "build",
                "-f",
                HERE / "judge/Dockerfile",
                "-t",
                "wattch-e44-judge:v1",
                root / "docker",
            ],
            check=True,
        )
        cfg = tomllib.loads((HERE / "agent.toml").read_text())
        for i, sha in enumerate(cfg["sha256"], 1):
            name = f"{cfg['model']}-{i:05d}-of-00002.gguf"
            download(
                f"https://huggingface.co/{cfg['repo']}/resolve/{cfg['revision']}/UD-Q3_K_XL/{name}",
                root / "weights" / name,
                sha,
            )
    print("Installed under", root)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument(
        "--model",
        action="store_true",
        help="also build Docker judge and download about 31 GB of weights",
    )
    args = p.parse_args()
    install(args.out.resolve(), args.model)

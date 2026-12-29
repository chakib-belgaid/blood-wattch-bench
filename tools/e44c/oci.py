"""Generate fixed, networkless OCI configurations for the USB Linux testbed."""

import argparse
import gzip
import hashlib
import json
import tarfile
from pathlib import Path

from audit import require
from meter import digest, write

from . import HERE, ROOT
from .judge import program

BASE = Path("/mnt/e44c")
PROFILE_SHA = "3320527d4568265ac97a077609b1bfd4cfd0d789eeb9239b7e094b1526675406"
RUNC_SHA = "6365b6142b042ad76e8bee7e9d2e55713f6ff67e7a764590257fc70b1a63fac8"
STEPS = ("build", "check", "capture", "judge")
MIB = 1024**2


def seccomp(profile):
    """Select the pinned Moby rules for Linux >=4.8, x86-64, no capabilities."""
    require(digest(profile) == PROFILE_SHA, "unexpected profile")
    doc = json.loads(profile.read_bytes())
    arch = next(a for a in doc["archMap"] if a["architecture"] == "SCMP_ARCH_X86_64")
    rules = []
    for rule in doc["syscalls"]:
        include = rule.pop("includes", {})
        exclude = rule.pop("excludes", {})
        rule.pop("comment", None)
        require(
            set(include) <= {"arches", "caps", "minKernel"}
            and include.get("minKernel", "4.8") == "4.8"
            and set(exclude) <= {"arches", "caps"},
            "unexpected seccomp rule",
        )
        if (
            include.get("caps")
            or "amd64" not in include.get("arches", ["amd64"])
            or "amd64" in exclude.get("arches", [])
        ):
            continue
        rules.append(rule)
    require(
        doc["defaultAction"] == "SCMP_ACT_ERRNO" and rules,
        "missing default seccomp policy",
    )
    return {
        "defaultAction": doc["defaultAction"],
        "defaultErrnoRet": doc["defaultErrnoRet"],
        "architectures": [arch["architecture"], *arch["subArchitectures"]],
        "syscalls": rules,
    }


def config(step, profile):
    require(step in STEPS, "unknown step")
    judge = step == "judge"
    root = "judgefs" if judge else "bench"
    args = (
        ["/usr/bin/python3", "-IB", "/opt/e44c.py"]
        if judge
        else ["/usr/bin/python3", "-B", "-m", "tools.e44c.workers", step]
    )
    capacity = (1536 if judge else 4096) * MIB
    mounts = [
        {
            "destination": "/proc",
            "source": "proc",
            "type": "proc",
            "options": ["nosuid", "noexec", "nodev", "ro"],
        },
        {
            "destination": "/sys",
            "source": "sysfs",
            "type": "sysfs",
            "options": ["nosuid", "noexec", "nodev", "ro"],
        },
        {
            "destination": "/dev",
            "source": "tmpfs",
            "type": "tmpfs",
            "options": ["nosuid", "strictatime", "mode=755", "size=65536k"],
        },
        {
            "destination": "/dev/shm",
            "source": "shm",
            "type": "tmpfs",
            "options": ["nosuid", "noexec", "nodev", "mode=1777", "size=65536k"],
        },
    ]
    for path, size in (("/work", 160), ("/tmp", 384 if judge else 1280)):
        mounts.append(
            {
                "destination": path,
                "source": "tmpfs",
                "type": "tmpfs",
                "options": ["nosuid", "nodev", "mode=1777", f"size={size}m"],
            }
        )
    if not judge:
        mounts.append(
            {
                "destination": "/artifacts",
                "source": str(BASE / "artifacts"),
                "type": "bind",
                "options": [
                    "rbind",
                    "nosuid",
                    "nodev",
                    "rw" if step == "build" else "ro",
                ],
            }
        )
    cpu = (
        {"cpus": "2", "period": 100000, "quota": 100000}
        if judge
        else {"cpus": "0,2"}
        if step == "capture"
        else {"cpus": "0-3"}
    )
    return {
        "ociVersion": "1.0.2",
        "root": {"path": str(BASE / root), "readonly": True},
        "process": {
            "terminal": False,
            "user": {"uid": 65534, "gid": 65534},
            "args": args,
            "cwd": "/work" if judge else "/",
            "env": [
                "HOME=/tmp/user",
                "PATH=/opt/blood:/usr/bin:/bin",
                "LC_ALL=C.UTF-8",
                "XDG_CACHE_HOME=/tmp/cache",
                "BLOOD_DB=/tmp/store",
            ],
            "noNewPrivileges": True,
            "capabilities": {
                n: []
                for n in (
                    "bounding",
                    "effective",
                    "inheritable",
                    "permitted",
                    "ambient",
                )
            },
            "rlimits": [
                {"type": "RLIMIT_NOFILE", "soft": 256, "hard": 256},
                {"type": "RLIMIT_CORE", "soft": 0, "hard": 0},
            ],
        },
        "hostname": "e44c",
        "mounts": mounts,
        "linux": {
            "namespaces": [
                {"type": t} for t in ("pid", "network", "ipc", "uts", "mount", "cgroup")
            ],
            "resources": {
                "pids": {"limit": 64 if judge else 256},
                "memory": {"limit": capacity, "swap": capacity},
                "cpu": cpu,
                "devices": [{"allow": False, "access": "rwm"}],
            },
            "seccomp": profile,
            "maskedPaths": [
                "/proc/asound",
                "/proc/acpi",
                "/proc/interrupts",
                "/proc/kcore",
                "/proc/keys",
                "/proc/latency_stats",
                "/proc/timer_list",
                "/proc/scsi",
                "/sys/firmware",
                "/sys/devices/virtual/powercap",
            ],
        },
    }


def pack(dist, dest):
    profile = seccomp(dist / "profile.json")
    require(digest(dist / "runc.amd64") == RUNC_SHA, "runtime checksum")
    dest.mkdir()
    for step in STEPS:
        write(dest / f"{step}.json", config(step, profile))
    (dest / "e44c.py").write_text(program())
    for name in ("judge-once", "install.sh", "libraries.sh"):
        (dest / name).write_bytes((HERE / name).read_bytes())
    with (
        gzip.GzipFile(
            filename=dest / "trusted.tar.gz", mode="xb", mtime=0
        ) as compressed,
        tarfile.open(fileobj=compressed, mode="w") as tar,
    ):
        for folder in ("tools/e44", "tools/e44b", "tools/e44c"):
            for p in sorted((ROOT / folder).rglob("*")):
                if p.is_file() and not p.is_symlink() and "__pycache__" not in p.parts:
                    member = tarfile.TarInfo(p.relative_to(ROOT).as_posix())
                    member.size = p.stat().st_size
                    member.mode = 0o644
                    with p.open("rb") as f:
                        tar.addfile(member, f)
    hashes = {p.name: digest(p) for p in sorted(dest.iterdir())}
    hashes.update(
        {"rootfs.tar.gz": digest(dist / "rootfs.tar.gz"), "runc.amd64": RUNC_SHA}
    )
    (dest / "SHA256SUMS").write_text(
        "".join(f"{h}  {name}\n" for name, h in hashes.items())
    )
    print(hashlib.sha256((dest / "SHA256SUMS").read_bytes()).hexdigest())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dist", type=Path)
    p.add_argument("dest", type=Path)
    args = p.parse_args()
    pack(args.dist, args.dest)

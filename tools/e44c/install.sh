#!/usr/bin/env bash
# Run once from a verified staging directory on the live USB OS. No system
# packages are installed. Builds, worker runs and model answers have separate roots.
set -euo pipefail
test "$(id -u)" = 0
test "$(uname -m)" = x86_64
test -e /usr/share/wattch-testbed/wattch-version.txt
test "$(findmnt -no FSTYPE --target /mnt/e44c)" = tmpfs
queues=$(systemctl list-units --no-pager --no-legend --state=activating,active,deactivating 'labqueue*.service')
if test -n "$queues"; then echo 'busy testbed' >&2; exit 1; fi
base=/mnt/e44c
test ! -e "$base/sealed"
echo "$1  SHA256SUMS" | sha256sum -c -
sha256sum -c SHA256SUMS
test -f "$base/chroot/home/b/rtlibs/rattle"
install -m755 runc.amd64 "$base/runc"
install -m755 judge-once "$base/judge-once"
install -m644 SHA256SUMS "$base/input-hashes"
for step in build check capture judge; do
  install -d -m755 "$base/$step"
  install -m644 "$step.json" "$base/$step/config.json"
done
test ! -e "$base/bench"
mkdir "$base/judgefs"
tar -xzf rootfs.tar.gz -C "$base/judgefs"
install -d -m755 "$base/judgefs/opt/rattle"
cp -a "$base/chroot/home/b/rtlibs/." "$base/judgefs/opt/rattle/"
chown -R root:root "$base/judgefs/opt/rattle"
cp -al "$base/judgefs" "$base/bench"
install -m644 e44c.py "$base/judgefs/opt/e44c.py"
tar -xzf trusted.tar.gz -C "$base/bench" --no-same-owner
install -d -m755 "$base/bench/artifacts"
install -d -m755 -o 65534 -g 65534 "$base/artifacts"
cd "$base"
./runc --version
./runc --root /run/e44c-runc run --bundle "$base/build" e44c-build > build-output.json
chown -R root:root artifacts
chmod -R a-w artifacts
./runc --root /run/e44c-runc run --bundle "$base/check" e44c-check > check-output.json
cmp build-output.json check-output.json
python3 -IB - <<'PY'
import hashlib, json, platform
from datetime import datetime
from pathlib import Path
entries = [Path(p) for p in ("runc","judge-once","input-hashes","judgefs/opt/e44c.py","check-output.json")]
entries += [Path(step, "config.json") for step in ("build","check","capture","judge")]
for base in map(Path,("bench/tools", "bench/opt/rattle", "artifacts")):
    entries.extend(p for p in base.rglob("*") if p.is_file())
def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()
manifest = {str(f): digest(f) for f in entries}
Path("manifest.json").write_text(json.dumps(manifest,sort_keys=True,indent=2)+"\n")
identity=digest(Path("manifest.json"))
def core(cpu):
    p = Path(f"/sys/devices/system/cpu/cpu{cpu}/topology")
    return [int((p/key).read_text()) for key in ("physical_package_id","core_id")]
info = dict(line.split(":",1) for line in Path("/proc/cpuinfo").read_text().split("\n\n")[0].splitlines() if ":" in line)
info = {k.strip():v.strip() for k,v in info.items()}
target = {
    "target": identity, "prepared_at": datetime.now().astimezone().isoformat(),
    "system": platform.system(), "arch":platform.machine(), "kernel":platform.release(),
    "cpu": info["model name"], "avx2": "avx2" in info["flags"].split(),
    "boot_id":Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
    "broker_core":core(0), "worker_core":core(2),
    "rattle_revision":Path("chroot/home/b/rattle-src/.git/HEAD").read_text().strip(),
}
Path("target.json").write_text(json.dumps(target,sort_keys=True,indent=2)+"\n")
Path("sealed").write_text(identity+"\n")
print("Environment",identity)
PY
./judge-once "$(cat sealed)" e44c-00000000000000000000000000000000 <<<'{"probe":true}'

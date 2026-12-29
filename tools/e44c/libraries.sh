#!/usr/bin/env bash
# After the pinned upstream bootstrap, produce interfaces and machine code only.
set -euo pipefail
c=/mnt/e44c/chroot
src=$c/home/b/rattle-src/rattle
test -x "$src/build/rattle"
if ! test -x "$c/usr/local/bin/bazel"; then
  curl -fsSL --retry 4 https://github.com/bazelbuild/bazelisk/releases/download/v1.31.0/bazelisk-linux-amd64 -o "$c/tmp/e44c-bazel"
  echo "37c6c243a5a0d2cb6a16a74012c108c47ae9eb5c0455251881e66e7f393a4ce1  $c/tmp/e44c-bazel" | sha256sum -c -
  install -m755 "$c/tmp/e44c-bazel" "$c/usr/local/bin/bazel"
fi
chroot --userspec=1000:1000 "$c" /usr/bin/env -i HOME=/home/b USER=b PATH=/home/b/.cargo/bin:/usr/local/bin:/usr/bin:/bin LC_ALL=C bash -ec '
cd ~/rattle-src/rattle
test "$(git rev-parse HEAD)" = 3237c1496bb7566637d2bacf51c67d8c984d4e56
git diff --exit-code --quiet
sha256sum build/rattle
bazel --batch build --jobs=8 --local_resources=memory=10000 --color=no --curses=no --noshow_progress --output_groups=code //library/{core,os,access,heap,global,alloc,std}
mkdir -p ~/rtlibs
install -m755 build/rattle ~/rtlibs/rattle
for crate in core os access heap global alloc std; do
  for ext in rti rtc rto rtb rtg rts; do
    file=bazel-bin/library/$crate/$crate.$ext
    if test -f "$file"; then install -m644 "$file" ~/rtlibs/; fi
  done
  test -s ~/rtlibs/$crate.rti
  test -s ~/rtlibs/$crate.rtc
done
cd ~/rtlibs
sha256sum *
'

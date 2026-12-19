#!/bin/bash
# Create a disposable build. Reads the inputs and never patches either checkout.
set -euo pipefail
umask 077
kit=$(cd "$(dirname "$0")" && pwd -P)
: "${VERE_SOURCE:?Set VERE_SOURCE to an absolute local git checkout of urbit/vere}"
: "${URBIT_SOURCE:?Set URBIT_SOURCE to an absolute urbit/urbit source root}"
: "${BRASS:?Set BRASS to the absolute path of the real brass.pill LFS file}"
: "${LAB_BUILD:?Set LAB_BUILD to an unused, absolute directory}"
for p in "$VERE_SOURCE" "$URBIT_SOURCE" "$BRASS" "$LAB_BUILD"; do
  [[ "$p" = /* && "$p" != *" "* ]] || { echo 'Use absolute paths without spaces' >&2; exit 1; }
done
for bin in git zig tar shasum; do command -v "$bin" >/dev/null; done
ref=697fc95ddd5fb787e1f71d8a383a2587f1538c94
git -C "$VERE_SOURCE" cat-file -e "$ref^{commit}"
check_hash() {
  test "$(shasum -a 256 "$1" | awk '{print $1}')" = "$2" || {
    echo "Input mismatch: $1. See README for the tested revision." >&2
    exit 1
  }
}
check_hash "$BRASS" b4babd14e9f1acbdb421b3c31c215ee637ad6691b7e382b99c6fd8991e623708
check_hash "$URBIT_SOURCE/pkg/arvo/sys/arvo.hoon" 1aea3ec9e9a9324b6247695503c90c0de1e6f73dde70b4bf5b7d134c7823fdc6
check_hash "$URBIT_SOURCE/pkg/arvo/sys/lull.hoon" 6c1b461ae5042e21cee0e433a439cecdbc83dd50ee2a3baba0a2a37ca0b627b8
test -f "$URBIT_SOURCE/pkg/base-dev/lib/default-agent.hoon"
mkdir "$LAB_BUILD"
cd "$LAB_BUILD"
mkdir vere
git -C "$VERE_SOURCE" archive "$ref" | tar -xf - -C vere
cp -R "$URBIT_SOURCE/pkg/arvo" "$URBIT_SOURCE/pkg/base-dev" .
test ! -e arvo/sys/vane/smtp.hoon
cp "$kit/arvo/sys/vane/smtp.hoon" arvo/sys/vane/
cp "$BRASS" brass.pill
(
  cd vere
  # This is an archive with no .git. Avoid applying to any parent repo.
  patch -p1 --batch < "$kit/vere/register.patch"
  patch -p1 --batch < "$kit/vere/isolate-test.patch"
  cp "$kit/vere/smtp.c" pkg/vere/io/smtp.c
  zig build -j"${JOBS:-5}" -Doptimize=ReleaseFast --summary failures
  binaries=(zig-out/*/urbit)
  [[ "${#binaries[@]}" = 1 && -x "${binaries[0]}" ]]
  ln -s "vere/${binaries[0]}" ../urbit
)
test -x urbit
printf 'Ready %s/urbit\n' "$LAB_BUILD"

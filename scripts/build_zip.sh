#!/bin/sh
# Build the release ZIP from the repository and the pinned library release.
set -eu

release=${1:-https://github.com/chrisbennight/tplink-easy-smart-rs/releases/download/v0.2.1}
root=$(cd "$(dirname "$0")/.." && pwd)
build=$root/build
integration=$build/tplink_easy_smart_udp

rm -rf "$build"
mkdir -p "$build/wheels"
cp -R "$root/custom_components/tplink_easy_smart_udp" "$integration"
mkdir "$integration/lib"

cd "$build/wheels"
curl -fsSLO "$release/SHA256SUMS"
grep '\.whl$' SHA256SUMS >wheels.sha256
while read -r _ wheel; do curl -fsSLO "$release/$wheel"; done <wheels.sha256
sha256sum -c wheels.sha256

for target in x86_64:musllinux:musl aarch64:musllinux:musl \
  x86_64:manylinux:gnu aarch64:manylinux:gnu; do
  cpu=${target%%:*} libc=${target##*:} policy=${target#*:}
  unzip -p ./*"${policy%:*}"*"$cpu.whl" '*.abi3.so' >"$integration/lib/$cpu-linux-$libc.so"
done
# The musl wheels have the most license files. Stop if another wheel has one that
# is missing here or differs.
unzip -qj ./*musllinux*x86_64.whl '*/licenses/*' -d "$integration/lib"
for wheel in ./*.whl; do
  unzip -qj "$wheel" '*/licenses/*' -d "$wheel.licenses"
  for file in "$wheel.licenses"/*; do cmp "$file" "$integration/lib/${file##*/}"; done
done

cd "$integration"
rm -f "$root/tplink_easy_smart_udp.zip"
zip -qr "$root/tplink_easy_smart_udp.zip" . -x "*__pycache__*"

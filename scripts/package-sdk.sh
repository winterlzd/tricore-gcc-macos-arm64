#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export COPYFILE_DISABLE=1
base="$PWD/.toolchain-build/prefix"
out="$PWD/dist/release"
mkdir -p "$out"
stage=$(mktemp -d "$PWD/.toolchain-build/relocate.XXXXXXXX")
trap 'rm -rf "$stage"' EXIT
sdk="$stage/aurix-sdk"
tools="$sdk/tools"
mkdir -p "$tools" "$sdk/build"
python3 scripts/make-portable.py "$base/tricore" "$tools/tricore" --max-minos 13.0
python3 scripts/make-portable.py "$base/aurix" "$tools/aurix" --aurix --max-minos 13.0
cp LICENSE THIRD_PARTY_NOTICES.md sources.lock.json "$sdk/"
mkdir -p "$tools/aurix/licenses/openocd" "$tools/aurix/licenses/gdb" "$tools/aurix/licenses/libusb"
cp -R build/ocd-direct/{COPYING,LICENSES,jimtcl/LICENSE} "$tools/aurix/licenses/openocd/"
cp build/gdb-src/COPYING* "$tools/aurix/licenses/gdb/"
cp .toolchain-build/libusb/COPYING "$tools/aurix/licenses/libusb/"
git -C build/illd archive --prefix=illd/ HEAD | tar -xf - -C "$sdk/build"
python3 scripts/verify-portable.py "$tools/tricore" --deny-path "$(brew --prefix)" \
    --deny-path "$base" --deny-path "$PWD/.toolchain-build/host" --report "$stage/validation.json"
python3 - "$stage" <<'PY'
from pathlib import Path
import sys
root = Path(sys.argv[1])
report = (root/'validation.json').read_text().replace(str(root), '${STAGE}').replace(str(Path.cwd()), '${SOURCE}')
Path('dist/release/validation.json').write_text(report)
(root/'aurix-sdk/tools/tricore/PORTABLE-VALIDATION.json').write_text(report)
PY
"$tools/aurix/bin/aurix-usb"
"$tools/aurix/bin/tricore-elf-gdb" --version
"$tools/aurix/direct/bin/openocd" -c 'adapter driver miniwiggler; version; shutdown'
tar -C "$tools" -czf "$out/tricore-gcc-13.4.1-macos-arm64-portable.tar.gz" tricore
tar -C "$stage" -czf "$out/aurix-sdk-macos-arm64.tar.gz" aurix-sdk
shasum -a 256 "$out/aurix-sdk-macos-arm64.tar.gz"

#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
out="$PWD/dist/release"
mkdir -p "$out"
export COPYFILE_DISABLE=1
src="$PWD/.toolchain-src/tricore-gcc-toolchain"
archive_repo() {
    local tree=$1 name=$2
    git -C "$tree" archive --format=tar --prefix="$name/" HEAD | gzip -1 > "$out/$name.tar.gz"
}
for name in tricore-gcc tricore-binutils-gdb tricore-newlib-cygwin; do
    archive_repo "$src/$name" "$name-source"
done
archive_repo build/gdb-src tricore-gdb-source
archive_repo build/ocd-direct openocd-source
archive_repo build/ocd-direct/jimtcl jimtcl-source
cp sources/{gmp-6.3.0,mpfr-4.2.2,mpc-1.4.1,isl-0.28}.tar.xz sources/libusb-1.0.29.tar.bz2 "$out/"
cp sources.lock.json LICENSE THIRD_PARTY_NOTICES.md "$out/"

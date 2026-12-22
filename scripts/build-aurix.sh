#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root"
prefix="${AURIX_PREFIX:-$root/tools/aurix}"
jobs=${JOBS:-$(sysctl -n hw.ncpu)}
mkdir -p build

cli() {
    mkdir -p "$prefix/bin"
    if [[ -z ${AURIX_PREFIX:-} ]]; then ln -sfn ../../../bin/aurix "$prefix/bin/aurix"; fi
    cc -Wall -O2 "$root/scripts/aurix-usb.c" $(pkg-config --cflags --libs libusb-1.0) \
        -o "$prefix/bin/aurix-usb"
}

# Never reset a checkout with local work or silently build a different release.
checkout() {
    local dir=$1 repo=$2 rev=$3
    if [[ ! -d $dir/.git ]]; then
        git init -q "$dir"
        git -C "$dir" remote add origin "${4:-https://github.com/$repo.git}"
    fi
    if ! git -C "$dir" rev-parse --verify HEAD >/dev/null 2>&1; then
        git -C "$dir" fetch --depth=1 origin "${5:-$rev}"
        git -C "$dir" checkout --detach "$rev"
    fi
    if [[ $(git -C "$dir" rev-parse HEAD) != "$rev" ]]; then
        echo "Expected $repo at $rev. Move $dir aside to fetch it." >&2
        exit 1
    fi
}

illd() {
    checkout build/illd Infineon/illd_release_tc2x a37c851ac3e41eaf47df807dadd58acfb93d3bd6
}

build_ocd() (
    local patch="$root/patches/$2" dest=$3
    cd "$1"
    shift 3
    git submodule update --init --depth 1 jimtcl
    if ! git apply --reverse --check "$patch" 2>/dev/null; then
        git apply "$patch"
    fi
    if [[ $dest == "$prefix/direct" ]]; then
        local families="$root/patches/openocd-aurix-families.patch"
        if ! git apply --reverse --check "$families" 2>/dev/null; then
            patch="$root/patches/openocd-tc264-pflash.patch"
            if ! git apply --reverse --check "$patch" 2>/dev/null; then
                git apply "$patch"
            fi
            git apply "$families"
        fi
        install -d "$dest/share/openocd/scripts/board/infineon"
        install -m 644 "$root/boards/tc264-pflash.cfg" "$dest/share/openocd/scripts/board/infineon/"
    fi
    ./bootstrap nosubmodule
    ./configure --prefix="$dest" --enable-internal-jimtcl --disable-werror "$@"
    gmake -j"$jobs"
    gmake install
    install -m 644 "$root/boards/tc264.cfg" "$dest/share/openocd/scripts/board/infineon/"
)

direct() {
    checkout build/ocd-direct openocd be5be49cab9639e55b19dacdd4e7310c84cbda02 \
        https://review.openocd.org/openocd refs/changes/02/10102/5
    build_ocd build/ocd-direct openocd-miniwiggler-tc26x.patch "$prefix/direct" --enable-miniwiggler --without-capstone
}

openocd() (
    checkout build/ocd tricore-oss/openocd d43246c04582fec6584d30c131be58d96ce7ff94
    build_ocd build/ocd openocd-tricore-deinit.patch "$prefix" --enable-tas-client \
        --enable-ftdi --enable-cmsis-dap
)

gdb() (
    checkout build/gdb-src tricore-oss/binutils-gdb 5be93fa1511e15b63741144daa06984006982a9f
    mkdir -p build/gdb-native
    cd build/gdb-native
    ../gdb-src/configure --prefix="$prefix" --target=tricore-elf \
        --disable-binutils --disable-ld --disable-gas --disable-sim --disable-gprof \
        --disable-werror --disable-nls --without-python --without-guile \
        --without-zstd --with-expat --with-system-zlib --with-gmp="${HOST_LIBS:-$(brew --prefix gmp)}" \
        --with-mpfr="${HOST_LIBS:-$(brew --prefix mpfr)}" CXXFLAGS='-O1 -g0'
    gmake -j"$jobs" all-gdb
    gmake install-gdb
)

example() {
    illd
    cmake -S examples/tc264 -B build/blink --toolchain "$root/cmake/tricore-toolchain.cmake"
    cmake --build build/blink --parallel "$jobs"
}

case ${1:-all} in
    illd|example|cli) "$1" ;;
    openocd|direct|gdb|all)
        if [[ ${1:-all} != gdb ]]; then cli; fi
        export PATH="$(brew --prefix texinfo)/bin:$PATH"
        if [[ ${1:-all} == all ]]; then
            openocd
            direct
            gdb
            example
        else
            "$1"
        fi ;;
    *) echo "Usage: $0 [all|cli|openocd|direct|gdb|illd|example]" >&2; exit 2 ;;
esac

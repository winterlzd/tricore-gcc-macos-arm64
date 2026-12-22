#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export MACOSX_DEPLOYMENT_TARGET=13.0 HOST_CC=clang HOST_CXX=clang++
export HOST_CXXFLAGS='-O1 -g0 -std=gnu++11 -Wno-non-pod-varargs -Wno-deprecated-declarations'
export HOST_LIBS="$PWD/.toolchain-build/host" JOBS="${JOBS:-$(sysctl -n hw.ncpu)}"
export TRICORE_PREFIX="$PWD/.toolchain-build/prefix/tricore"
export AURIX_PREFIX="$PWD/.toolchain-build/prefix/aurix"
export PATH="$(brew --prefix texinfo)/bin:$PATH"
export PKG_CONFIG_LIBDIR="$HOST_LIBS/lib/pkgconfig" PKG_CONFIG_PATH=''
export LDFLAGS='-Wl,-headerpad_max_install_names'
bash scripts/fetch-sources.sh
bash scripts/build-host-libs.sh
bash scripts/build-toolchain.sh binutils
python3 scripts/stage-target-runtime.py "$TRICORE_PREFIX"
bash scripts/build-toolchain.sh host-gcc
bash scripts/build-aurix.sh illd
bash scripts/build-aurix.sh direct
bash scripts/build-aurix.sh gdb
bash scripts/release-sources.sh
bash scripts/package-sdk.sh

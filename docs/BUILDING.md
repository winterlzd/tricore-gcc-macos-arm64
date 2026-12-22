# Building and portable packaging

## Current build provenance

For the v1.1.0 SDK use [the release build](RELEASING.md). Apple Clang builds
GCC, binutils, OpenOCD, Jim Tcl, GDB, aurix-usb, GMP, MPFR, MPC, ISL and libusb
from source with `MACOSX_DEPLOYMENT_TARGET=13.0`. The GCC sources receive the
two patches in `patches/`. `stage-target-runtime.py` verifies the previous
13.4.1 archive and extracts only TriCore target headers, OS sources and runtime
libraries (Newlib, libgcc, libstdc++). These run on the target chip. The host
executables and plugins are rebuilt. To rebuild the target libraries too,
use the full bootstrap below in a separate clean checkout.

## Toolchain build

Building requires Apple Silicon, Xcode Command Line Tools, Python 3, Homebrew,
and the following build dependencies. Running the prebuilt toolchain requires no Homebrew.

```bash
brew install gcc make gmp mpfr libmpc isl
bash scripts/fetch-sources.sh
bash scripts/build-toolchain.sh
```

`fetch-sources.sh` verifies and unpacks the supplied toolchain source archive into
`.toolchain-src/` if available. Otherwise it fetches the locked upstream commits
directly. It does not fetch iLLD or a board project.
`apply-toolchain-patches.sh` is idempotent for the already-patched source archive.

Build stages are binutils, GCC stage 1, Newlib, GCC stage 2/libgcc, then C++ libraries
for the default ABI and tc161. GDB, simulator and QEMU are not built.
The build uses Homebrew GNU Make and host GCC, `gnu11` for host C, `gnu++11` for host C++.
The generated C++ Makefile's automatic multilib traversal is disabled and the
default/tc161 libraries are installed explicitly; this change is in the build script.

Optional environment overrides:

```bash
JOBS=4 HOST_CC=/path/to/gcc HOST_CXX=/path/to/g++   bash scripts/build-toolchain.sh
```

Build markers are kept in `.toolchain-build/`. Use a fresh build directory when
changing source, compiler versions, deployment target or configure options.

## Host library source

`scripts/build-host-libs.sh` downloads and verifies the five library archives
using `sources.lock.json` and installs them in `.toolchain-build/host`.

Use an isolated prefix for rebuilt libraries, then ensure the new compiler loads
those versions before packaging. Replacing library binaries changes manifest hashes;
regenerate and verify the package rather than reusing the old validation record.

## Make the toolchain portable

For a fresh toolchain built into `tools/tricore/`:

```bash
python3 scripts/make-portable.py tools/tricore dist/tricore
python3 scripts/verify-portable.py dist/tricore --report dist/validation.json
```

The packaging script copies its input, recursively gathers non-system dylibs,
changes references to `@loader_path`, ad-hoc signs changed Mach-O images,
checks dependency closure, and records SHA-256 hashes and source paths.
It does not modify the input toolchain or installed Homebrew libraries.
For this project's license-complete release, also include `licenses/`, notices,
build scripts, patches and the matching source download assets as described in RELEASING.md.

## Minimum macOS version

The SDK packaging step checks the arm64 architecture, signatures and `minos`
of every Mach-O file in the compiler and debugger packages. The maximum
permitted deployment target is macOS 13.0. The SwiftUI application targets
macOS 26.0. The local release was exercised on macOS 27.3.1. Compatibility on
macOS 13 still needs a runtime test there.

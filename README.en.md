# TriCore GCC for macOS Apple Silicon

[简体中文](README.md) · **English** · [日本語](README.ja.md)

Native arm64 TriCore GCC builds for macOS, with bundled host libraries, source patches, and relocation checks.

Based on [NoMore201/tricore-gcc-toolchain](https://github.com/NoMore201/tricore-gcc-toolchain), this community project provides a prebuilt toolchain for Apple Silicon, build patches, bundled host libraries, and verification scripts. The release is maintained by the community independently of Infineon.

On December 21, 2026, an Apple Silicon Mac was used to create a project for the Infineon AURIX TC264DA, cross-compile it, flash it over USB, and verify a continuously blinking LED on a Seekfree board. [Hardware test and reproduction steps](docs/AURIX-CLI.md#逐飞-tc264da-闪灯实测) · [Blink source](examples/tc264/seekfree-blink.c)

## Choose TricoreKit or the aurix CLI

[Download TricoreKit v1.3.0](https://github.com/winterlzd/tricore-gcc-macos-arm64/releases/download/v1.3.0/TricoreKit-macos-arm64.zip) · [Standalone CLI](https://github.com/winterlzd/tricore-gcc-macos-arm64/releases/download/v1.3.0/aurix-cli.tar.gz) · [Toolchain and checksums](https://github.com/winterlzd/tricore-gcc-macos-arm64/releases/tag/v1.3.0)

TricoreKit is a native desktop app for macOS 26 or later. Unzip and open the app, then select **Download and Set Up** on first launch to install the toolchain. Press `⌘N` to create a project or `⌘O` to open an existing one. TricoreKit and the CLI share projects, dependency caches, and a local debug service. [TricoreKit guide](desktop/README.md) · [Install the standalone aurix CLI](#install-the-aurix-cli)

Version 1.3.0 adds board examples, a serial assistant, and multicore debugging. The 14 board profiles cover 11 devices or series across the TC2xx, TC3xx, and TC4xx families. Previous hardware tests covered basic debugging and PFlash programming on the TC264DA and the Longqiu TC387QP. Hardware testing for the TC264D is pending. Live features for the other eight targets are experimental. [Target settings, driver versions, and startup restrictions](docs/AURIX-CLI.md#工程目标)

## TricoreKit preview

**Dashboard.** Open a project to check the target chip, debugger, and connection status for each core. Press `⌘B` to build and open the flashing panel from **Current firmware**.

![Dark workspace showing a dual-core TC264DA, a 2.5 MiB PFlash layout, and the Blink project's firmware.elf](docs/screenshots/dashboard.png)

**Offline Preview.** Check which sectors an ELF, HEX, BIN, or S19 image touches without connecting a board. The TC264DA example contains 13.04 KiB of data and highlights `PF0:S0` and `PF0:S1` in blue. Connect the target and run a live preview to determine the actual erase and write ranges.

![Offline preview showing firmware in the first two PF0 sectors, with PF1 untouched](docs/screenshots/flash-preview.png)

**Language, appearance, and development settings.** Press `⌘,` to choose Simplified Chinese, English, or Japanese and select a light, dark, or system appearance. You can also restore the previous project on launch, set the device refresh interval and parallel build jobs, and manage the shared cache. [Settings guide](desktop/README.md#设置)

![Light settings view with Simplified Chinese, project restoration, a two-second refresh interval, and automatic parallel builds](docs/screenshots/settings.png)

## Install the aurix CLI

On an Apple Silicon Mac running macOS 13 or later with Xcode Command Line Tools and Python 3.9 or later installed, run the command below. It requires neither a repository clone nor `sudo`.

```bash
curl -fsSL https://raw.githubusercontent.com/winterlzd/tricore-gcc-macos-arm64/main/install.sh | bash
```

The installer adds `aurix` to your zsh or bash `PATH`. Open a new terminal to [create and build your first project](#aurix-debugging-and-peripheral-development). The first project setup downloads the required toolchain and libraries. `aurix status` reports the target configuration, PFlash capacity, and active connections. During flashing, the terminal displays progress by stage.

## Current release and supported configurations

| Item | Current release |
| --- | --- |
| Compiler | TriCore GCC / G++ 13.4.1 for `tricore-elf` |
| Host | Apple Silicon / arm64 |
| macOS requirements | TricoreKit requires macOS 26 or later. The aurix CLI, GCC, and SDK target macOS 13.0 or later. |
| Verified target | `-mcpu=tc26xx` with the TC1.6.1 target runtime |
| C++ runtime | Installed for the default ABI and `tc161`. Support for other ABIs may vary. |
| Target libraries | Newlib, libgcc, and libstdc++ under `tools/tricore/` |
| Host dependencies | GMP 6.3.0, MPFR 4.2.2, MPC 1.4.1, and ISL 0.28, all bundled |
| Optional components | [AURIX debugging and iLLD](docs/AURIX.md), built separately from the portable GCC package |
| Excluded components | QEMU and Infineon TAS Server |

The prebuilt toolchain runs without Homebrew. Install CMake, Ninja, or other build tools as needed by your project.

The GUI and CLI share the [v1.3.0 SDK](https://github.com/winterlzd/tricore-gcc-macos-arm64/releases/download/v1.3.0/aurix-sdk-macos-arm64.tar.gz), cached by version and SHA-256. This release reuses the previous toolchain and updates the debug service protocol to version 4. Finish any active tasks and stop the old debug service before upgrading. Pre-release tests ran on macOS 27.3.1. Testing on a Mac running macOS 13 is pending.

## Quick start

Download and extract the portable toolchain archive. Preserve the full `tricore/` directory structure and executable permissions.

```bash
source "/path/to/tricore/env.sh"
tricore-elf-gcc --version
tricore-elf-gcc -mcpu=tc26xx -O2 -c main.c -o main.o
```

If the toolchain is in your current working directory, use the following commands.

```bash
source ./tools/tricore/env.sh
tricore-elf-gcc --version
```

`env.sh` supports bash and zsh. You can also invoke the compiler by its absolute path. Copy the entire `tools/tricore/` directory to keep the internal compiler executables, headers, and runtime libraries together. The toolchain runs without setting `DYLD_LIBRARY_PATH`, `GCC_EXEC_PREFIX`, or `LIBRARY_PATH`.

## Use with CMake

`cmake/tricore-toolchain.cmake` looks for the toolchain in this repository's `tools/tricore/` directory by default. You can specify a different installation path and CPU explicitly.

```bash
cmake -S /path/to/project -B /path/to/build \
  -DCMAKE_TOOLCHAIN_FILE=/path/to/repo/cmake/tricore-toolchain.cmake \
  -DTRICORE_TOOLCHAIN_ROOT=/path/to/tricore \
  -DTRICORE_CPU=tc26xx
cmake --build /path/to/build
```

This repository includes a [TC264 RAM example](examples/tc264). Other firmware needs startup code, a chip configuration, and a memory layout appropriate to its target. Use a fresh CMake build directory after moving the toolchain so CMake picks up the new compiler path.

## AURIX debugging and peripheral development

After [installing the aurix CLI](#install-the-aurix-cli), create a Seekfree TC264 project from any working directory, build the firmware, and preview flashing offline. [CLI guide for the background debug service and MCP](docs/AURIX-CLI.md)

```bash
aurix new my_project --board seekfree-tc264
cd my_project
aurix doctor
aurix build
aurix flash --dry-run
```

`aurix new` downloads the SDK, the selected board's libraries, and CMake if needed. It stores them in `~/Library/Caches/aurix/` and reuses the cache for future projects targeting the same board. Use `--board longqiu-tc264` for a Longqiu board. `aurix uninstall` removes the CLI, its cache, and the `PATH` entries added by the installer. Project files are kept.

Use `--example` to create a board example with aurix v1.3.0.

```bash
aurix new blink --board seekfree-tc264 --example blink
aurix new uart --board longqiu-tc387 --example uart
cd uart
aurix build
aurix flash --dry-run
aurix disassemble main
```

[Board examples](docs/AURIX-CLI.md#板级示例) include `blink`, `gpio`, `uart`, `stm`, `pwm`, `adc`, `can` and `multicore`. Single-core TC22x and TC23x targets support the first seven. PWM uses software timing and CAN uses internal loopback. Check `board.h`, `target.cmake` and boot settings against the schematic before running these development examples. Cross-builds have been tested offline. Hardware validation is pending.

In TricoreKit, use ⌘N to choose an example, ⌘K for the [serial assistant](desktop/README.md#串口助手) and ⌘D for per-core debugging. To plot the UART example, select 115200 8N1 and Seekfree Float32, then send `1.5` on CH1. Watch expressions and backtraces halt the selected core. End active debugging and run `aurix daemon stop` once if an older service is running.

Connecting a miniWiggler for the first time resets the board. Disconnect power to motors and other actuators before connecting the board. The commands above preview the operation offline. [Flashing walkthrough for the Seekfree TC264DA blink example](docs/AURIX-CLI.md#逐飞-tc264da-闪灯实测)

On Apple Silicon, you can build tricore-oss OpenOCD, TriCore GDB, and the USB detection tool from source and use the existing GCC toolchain to compile the Infineon iLLD TC26B example.

```bash
brew install make autoconf automake libtool pkgconf texinfo gmp mpfr libusb libftdi hidapi cmake
scripts/build-aurix.sh
python3 scripts/verify-aurix.py
```

OpenOCD is available in a direct miniWiggler USB build without a TAS dependency and a tricore-oss TAS client build. Debugging defaults to RAM on the TC264. The direct USB build can also probe PFlash, check for blank sectors, and export readable pages. Hardware testing on the TC264DA covered writing and verifying a 256-byte program in the first PF1 sector, launching it under the debugger, and erasing the sector. [Boards, pre-connection checks, GDB commands, and test coverage](docs/AURIX.md)

## Portability and verification

GMP, MPFR, MPC, and ISL are bundled under `tools/tricore/lib/host/`. `cc1`, `cc1plus`, `lto1`, `tricore-elf-lto-dump`, and the four dynamic libraries use relative `@loader_path` references for bundled dependencies. Modified Mach-O files are ad-hoc signed. Runtime dependencies come from the toolchain directory and macOS system libraries.

Run the verifier with Python 3 and the macOS `otool` and `codesign` utilities available.

```bash
python3 scripts/verify-portable.py tools/tricore
```

Verification covered C compilation and linking, C++17 compilation and minimal linking, LTO, static archives, and HEX/BIN export. The generated ELFs target TC1.6.1 and contain no unresolved symbols. The relocated copy passed testing in a directory with spaces and Chinese characters after compiler-related environment variables were cleared and access to Homebrew, the original toolchain volume, and the original project directory was blocked. [Validation results](docs/VALIDATION.json)

Paths in the published results are normalized. Actual binary hashes are recorded in `PORTABLE-MANIFEST.json`. GCC `-v` shows the original build paths as configuration history. Tools and target libraries are resolved from the current installation path.

Portability testing on a second physical Mac is pending. The verifier generates test ELFs for compile and link checks. See the AURIX documentation for debugging results on the TC264DA hardware. [AURIX documentation](docs/AURIX.md)

## Build from source

See the [TricoreKit build and run instructions](desktop/README.md#运行) and the [toolchain build guide](docs/BUILDING.md). `sources.lock.json` pins commits for the three toolchain source trees and records versions, URLs, and checksums for the four host libraries. Each release provides upstream source archives by component, with the corresponding patches in `patches/` at that release's tag. [Source downloads and verification](sources/README.md)

## Licenses and source availability

The project's original standalone scripts, configuration, and documentation use the [MIT License](LICENSE). GCC, binutils, runtime libraries, patches, and other third-party components retain their respective licenses. GCC source patches follow the licenses of the files they modify, and the applicable runtime library exceptions are preserved for libstdc++ patches. Component copyrights and license texts are available in `licenses/` and ship with the portable binary archive. [Third-party notices](THIRD_PARTY_NOTICES.md)

When publicly distributing GPL or LGPL binaries, provide the corresponding source and build and packaging materials. The `sources/` and `patches/` directories, scripts, and recipes correspond to the current release. Use the component source archives to provide third-party source code. [Source locations and downloads](sources/README.md)

Official references. [GNU GPL FAQ](https://www.gnu.org/licenses/gpl-faq.en.html#DistributeExtendedBinary) · [LGPLv3](https://www.gnu.org/licenses/lgpl-3.0.html) · [GCC Runtime Library Exception](https://www.gnu.org/licenses/gcc-exception-3.1.html)

## GitHub releases

The Git repository tracks documentation, licenses, version locks, patches, scripts, and configuration. Binaries and third-party source archives are attached to the same GitHub release. `.gitignore` excludes `tools/tricore/`, `sources/*.tar.*`, and generated source and build directories. [Release steps and asset checklist](docs/RELEASING.md)

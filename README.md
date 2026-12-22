# TriCore GCC for macOS Apple Silicon

Native arm64 TriCore GCC builds for macOS, with bundled host libraries,
source patches and relocation checks.

本项目基于 [NoMore201/tricore-gcc-toolchain](https://github.com/NoMore201/tricore-gcc-toolchain)，
提供 macOS Apple Silicon 原生预编译工具链、构建补丁、宿主动态库打包和验证脚本。
这是社区构建与便携发行项目，不代表 Infineon 官方发行版。

**2026-12-21 实板验证通过**：在 Apple Silicon Mac 上完成了英飞凌 AURIX TC264DA 的工程创建、交叉编译、USB 烧录和上板运行。逐飞核心板的 LED 持续闪烁，全程使用 macOS。[查看实测记录与复现步骤](docs/AURIX-CLI.md#逐飞-tc264da-闪灯实测) · [闪灯源码](examples/tc264/seekfree-blink.c)

## 选择 TricoreKit 或 aurix CLI

[下载 TricoreKit v1.1.0](https://github.com/winterlzd/tricore-gcc-macos-arm64/releases/download/v1.1.0/TricoreKit-macos-arm64.zip) · [独立 CLI](https://github.com/winterlzd/tricore-gcc-macos-arm64/releases/download/v1.1.0/aurix-cli.tar.gz) · [工具链与校验文件](https://github.com/winterlzd/tricore-gcc-macos-arm64/releases/tag/v1.1.0)

两种入口可以独立使用。原生 [TricoreKit](desktop/README.md) 提供工作台、工程管理、编译构建、固件烧录和调试。应用内置后端，首次启动即可从窗口准备工具链，无需安装命令行入口。已有工程可以直接打开。

新建工程可选 TC2xx、TC3xx、TC4xx 共 11 个型号或系列。全部支持本地构建和离线镜像分析。在线烧录与调试限 TC264DA、TC264D，具体编译参数和支持范围见[工程模板](docs/AURIX-CLI.md#工程目标)。

```bash
./desktop/build-app.sh
open desktop/dist/TricoreKit.app
```

习惯终端的用户可以只安装下面的 CLI。`aurix status` 显示目标配置、PFlash 容量和已有连接，烧录时终端自动显示分阶段进度条。

## 一键安装 aurix CLI

在装有 Xcode Command Line Tools 和 Python 3.9+ 的 Apple Silicon Mac（macOS 13 或更新版本）上，打开终端运行以下命令即可安装，无需克隆仓库或使用 `sudo`。

```bash
curl -fsSL https://raw.githubusercontent.com/winterlzd/tricore-gcc-macos-arm64/main/install.sh | bash
```

脚本会自动将 `aurix` 加入 zsh 或 bash 的 `PATH`。新开终端后即可[创建并构建第一个项目](#aurix-调试与外设开发)。首次创建项目时会自动下载所需的工具链和库。

## 当前版本和支持范围

| 项目 | 当前发行内容 |
| --- | --- |
| 编译器 | TriCore GCC / G++ 13.4.1，目标 `tricore-elf` |
| 宿主机 | Apple Silicon / arm64 |
| 系统要求 | TricoreKit 需要 macOS 26+。aurix CLI、GCC 和 SDK 以 macOS 13.0 为最低部署目标 |
| 已验证目标 | `-mcpu=tc26xx`，使用 TC1.6.1 目标运行库 |
| C++ 运行库 | 本次构建安装默认 ABI 和 `tc161`；其他 ABI 的 C++ 库不承诺可用 |
| 目标库 | Newlib、libgcc、libstdc++，具体文件保存在 `tools/tricore/` |
| 宿主依赖 | GMP 6.3.0、MPFR 4.2.2、MPC 1.4.1、ISL 0.28，均随包提供 |
| 可选开发组件 | [AURIX 调试与 iLLD](docs/AURIX.md)，单独构建，未打入 GCC 便携包 |
| 未包含 | QEMU、Infineon TAS Server |

直接使用预编译工具链不需要 Homebrew。CMake、Ninja 等工程构建系统按项目需要单独提供。
v1.1.0 重新编译了 macOS 宿主程序及依赖，逐个检查了 arm64 架构、最低系统版本、动态库路径和临时签名。发布前本地测试系统为 macOS 27.3.1，尚未在 macOS 13 实机验证。GUI 与 CLI 均使用 [v1.1.0 SDK](https://github.com/winterlzd/tricore-gcc-macos-arm64/releases/download/v1.1.0/aurix-sdk-macos-arm64.tar.gz)，按版本和 SHA-256 区分缓存。

## 快速使用

下载并解压便携二进制包，保留 `tricore/` 的完整目录结构和执行权限：

```bash
source "/你的路径/tricore/env.sh"
tricore-elf-gcc --version
tricore-elf-gcc -mcpu=tc26xx -O2 -c main.c -o main.o
```

如果使用当前工作目录中的工具链：

```bash
source ./tools/tricore/env.sh
tricore-elf-gcc --version
```

`env.sh` 支持 bash 和 zsh。也可以直接用绝对路径调用编译器。
只复制 `bin/` 会缺少内部编译程序、头文件和运行库；请完整复制 `tools/tricore/`。
不需要配置 `DYLD_LIBRARY_PATH`、`GCC_EXEC_PREFIX` 或 `LIBRARY_PATH`。

## 在 CMake 工程中使用

配套 `cmake/tricore-toolchain.cmake` 默认从本项目的 `tools/tricore/` 查找工具链，
也允许显式指定安装位置和 CPU：

```bash
cmake -S /你的工程 -B /你的构建目录   -DCMAKE_TOOLCHAIN_FILE=/本项目/cmake/tricore-toolchain.cmake   -DTRICORE_TOOLCHAIN_ROOT=/你的路径/tricore   -DTRICORE_CPU=tc26xx
cmake --build /你的构建目录
```

仓库提供 [TC264 RAM 示例](examples/tc264)，其他固件需匹配各自的启动代码、芯片配置和内存布局。
更换工具链安装路径时请使用新的 CMake 构建目录，避免复用旧编译器缓存。

## AURIX 调试与外设开发

安装 [aurix CLI](#一键安装-aurix-cli) 后，在任意工作目录创建逐飞 TC264 项目、编译固件并离线预演烧录。常驻调试服务和 MCP 的用法见 [CLI 文档](docs/AURIX-CLI.md)。

```bash
aurix new my_project --board seekfree-tc264
cd my_project
aurix doctor
aurix build
aurix flash --dry-run
```

`aurix new` 自动下载 SDK、所选板型的库和缺少的 CMake，存放在 `~/Library/Caches/aurix/`。龙邱板使用 `--board longqiu-tc264`。再次创建同板型项目可复用缓存。`aurix uninstall` 删除 CLI、缓存和安装脚本写入的 `PATH` 配置，保留项目文件。

首次连接 miniWiggler 会复位开发板。接板前先断开电机等执行器电源。上面的命令只进行离线预演，实际烧录请参考[逐飞 TC264DA 闪灯实测](docs/AURIX-CLI.md#逐飞-tc264da-闪灯实测)。

在 Apple Silicon 上从源码构建 tricore-oss OpenOCD、TriCore GDB 和 USB 检测工具，
并用现有 GCC 编译 Infineon iLLD TC26B 示例：

```bash
brew install make autoconf automake libtool pkgconf texinfo gmp mpfr libusb libftdi hidapi cmake
scripts/build-aurix.sh
python3 scripts/verify-aurix.py
```

提供 miniWiggler USB 直连版（无需 TAS）和 tricore-oss TAS 客户端版。TC264 默认调试 RAM，直连版还可探测 PFlash、检查空白扇区和导出可读页。TC264DA 已实测 PF1 首扇区的 256 字节程序写入、校验、调试启动和擦除。
板卡、接线前检查、GDB 命令和验证范围见 [docs/AURIX.md](docs/AURIX.md)。

## 便携处理和验证

GMP、MPFR、MPC、ISL 放在 `tools/tricore/lib/host/`。
`cc1`、`cc1plus`、`lto1`、`tricore-elf-lto-dump` 及四个动态库之间的依赖
已改为 `@loader_path` 相对路径；修改后的 Mach-O 文件使用 ad-hoc 签名。
除 macOS 系统库外，运行依赖从工具链内部加载。

在 Python 3 和 macOS `otool`、`codesign` 可用时执行：

```bash
python3 scripts/verify-portable.py tools/tricore
```

已经验证 C 编译/链接、C++17 编译及最小链接、LTO、静态归档、HEX/BIN 导出，
生成 ELF 的架构为 TC1.6.1 且没有未解析符号。
副本曾移动到包含空格和中文的目录，在禁止读取 Homebrew、原工具链卷和原工程目录、
清空编译器相关环境变量后完成测试。见 `docs/VALIDATION.json`。
路径在公开记录中已归一化，实际二进制哈希位于 `PORTABLE-MANIFEST.json`。
GCC `-v` 中的原构建路径是历史配置记录；当前工具和目标库按实际安装位置查找。

尚未在另一台物理 Mac 上验证。验证脚本生成的 ELF 不是板卡固件。TC264DA 的实机调试记录见 [AURIX 文档](docs/AURIX.md)。

## 从源码构建

参见 [docs/BUILDING.md](docs/BUILDING.md)。
`sources.lock.json` 固定了三套工具链源码提交及四个宿主库的版本、URL、校验值。
`sources/tricore-toolchain-source.tar.gz` 保存了本次实际使用的工具链源码，已含两个 GCC 补丁。
`sources/` 中另附四个宿主库的原始源码包及安装时的 Homebrew 配方。

## 许可证和源码提供

本项目自行编写的独立脚本、配置和文档使用 [MIT](LICENSE)。
该许可证不替换 GCC、binutils、运行库、补丁或任何第三方组件的许可证。
GCC 源码补丁沿用被修改文件的原许可；libstdc++ 补丁涉及的运行库例外一并保留。
各组件版权和许可保存在 `licenses/`，详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
便携二进制包内也包含这些许可文本。

公开提供 GPL/LGPL 二进制时，请同时提供对应源码及构建/打包材料。
本项目提供的 `sources/`、`patches/`、脚本和配方用于对应当前发行内容；
不要仅将仓库的自动源码 ZIP 作为第三方组件源码的替代品。
来源和下载说明见 [sources/README.md](sources/README.md)。
官方规则：[GNU GPL FAQ](https://www.gnu.org/licenses/gpl-faq.en.html#DistributeExtendedBinary)、
[LGPLv3](https://www.gnu.org/licenses/lgpl-3.0.html)、
[GCC Runtime Library Exception](https://www.gnu.org/licenses/gcc-exception-3.1.html)。

## GitHub 发布

Git 仓库保存 README、许可、固定版本清单、补丁、脚本和配置。
二进制和第三方源码压缩包作为同一 Release 的附件发布。
`tools/tricore/`、`sources/*.tar.*`、生成的源码/构建目录已在 `.gitignore` 中排除。
发布步骤和附件清单见 [docs/RELEASING.md](docs/RELEASING.md)。

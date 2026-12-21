# AURIX 开发与调试

统一入口见 [aurix CLI 与 MCP](AURIX-CLI.md)。以下记录底层工具构建、原始命令与历史实测范围。

从仓库根目录执行。默认目标沿用 `tc26xx`，示例针对 TC264 的 TC26B 步进。
可选工具安装到 `tools/aurix/`，依赖本机 Homebrew 动态库。原有 `tools/tricore/` 和 GCC 便携包保持独立。

## 构建和离线检查

准备 Xcode Command Line Tools、Homebrew、Python 3 和本项目的 GCC 工具链。

```bash
brew install make autoconf automake libtool pkgconf texinfo gmp mpfr libusb libftdi hidapi cmake
scripts/build-aurix.sh all
export PATH="$PWD/tools/aurix/bin:$PATH"
python3 scripts/verify-aurix.py
```

也可单独执行 `scripts/build-aurix.sh direct`（直连版）、`openocd`（TAS 版）、`gdb`、`illd` 或 `example`。
`example` 自动拉取 iLLD。首次构建需访问 GitHub 和 review.openocd.org，后续复用 `build/` 下的固定提交。
GNU 构建目录请使用没有空格的路径。`JOBS=4` 可限制并行度。

| 组件 | 构建内容 |
| --- | --- |
| [OpenOCD 直连版](https://review.openocd.org/c/openocd/+/10102/5) | 固定 Gerrit 评审版本，包含 [miniWiggler 驱动 9908/7](https://review.openocd.org/c/openocd/+/9908/7)。本地补丁添加 TC26x 系列映射，握手后使用配置的时钟，并报告 OSTATE 读取失败 |
| [OpenOCD](https://github.com/tricore-oss/openocd/tree/d43246c04582fec6584d30c131be58d96ce7ff94) | `aurix_support`、固定子模块 Jim Tcl、TAS 客户端、FTDI 和 CMSIS-DAP。补丁修复初始化前退出时释放空寄存器缓存的崩溃 |
| [GDB](https://github.com/tricore-oss/binutils-gdb/tree/5be93fa1511e15b63741144daa06984006982a9f) | macOS arm64 原生进程，`tricore-elf` 目标和 TriCore 寄存器、反汇编支持。使用系统 zlib，未启用 Python 和 Guile |
| [iLLD](https://github.com/Infineon/illd_release_tc2x/tree/a37c851ac3e41eaf47df807dadd58acfb93d3bd6) | TC2x V1.23.0 源码位于 `build/illd`，保留上游许可和示例配置 |

离线检查覆盖宿主架构、USB 枚举、适配器、板卡配置解析、ELF 内存范围和 GDB 读取符号及指令。检查不会连接目标。未发现 USB 设备时仍可完成离线检查。

## miniWiggler USB 直连

`aurix-usb` 使用 libusb 只读枚举本机 Infineon 和 FTDI 设备。`058b:0043` 对应 miniWiggler JDS。普通 FTDI 设备也会显示，枚举成功不能证明调试链路可用。

`tools/aurix/direct/bin/openocd` 通过 `miniwiggler` 驱动和内置 MPSSE/libusb 操作 FT2232H 通道 A，支持 `ifxdap`，无需 DAS 或 TAS Server。板卡配置根据当前 OpenOCD 的适配器列表选择驱动。普通 `ftdi` 适配器只有 JTAG/SWD。

**实机检查会硬件复位，可能暂停 CPU。** 仅在板卡可安全复位时运行。将 `SERIAL` 替换为探针序列号。可用 `ioreg -p IOUSB -l -w0` 查看。

```bash
tools/aurix/direct/bin/openocd -f board/infineon/tc264.cfg \
  -c 'adapter serial SERIAL' -f scripts/probe-tc26x.tcl
```

脚本检查 `SCU_CHIPID` 和两个 `CPU_ID`，不烧写 Flash。预期 TAP ID 由配置指定，不能用作识别证据。实测 TriBoard V3.5 可完成 DAP 握手，但 OSTATE 读取出现 `IOINFO=0x0004`，尚未验证芯片型号。出现此错误时请检查目标供电、PORST 状态及板载调试器的 DAP 连接和跳线，先解决寄存器访问问题再下载程序。

## 可选 TAS 连接

`tools/aurix/bin/openocd` 使用 tricore-oss 的 `tas_client`。下表中的板卡配置均可在该版本中找到。
把探针连接到运行 [Infineon TAS Server](https://softwaretools.infineon.com/tools/com.ifx.tb.tool.infineontoolaccesssockettas) 的受支持主机，在该主机按厂商要求安装 USB 驱动，确认 TAS 能识别探针和已供电的目标板。使用远端 TAS 时，Mac 无需枚举到探针。

| 板卡 | OpenOCD 配置 | 范围 |
| --- | --- | --- |
| TC264 B 步进 | `board/infineon/tc264.cfg` | 双核，预期 ID `0x201e8083`，仅调试 RAM |
| KIT_AURIX_TC277_TFT | `board/infineon/appkit_tc277_tft.cfg` | 上游三核配置 |
| KIT_AURIX_TC297_TRB | `board/infineon/kit_aurix_tc297_trb.cfg` | 上游三核配置 |

TAS 版保持 RAM 配置。其他上游板卡文件见 `tools/aurix/share/openocd/scripts/board/infineon/`。

## TC264 PFlash 读取（直连版）

逐飞下载器 `DAS JDS TriBoard TC3XX V2.0` 在 2 MHz 下实测读到 TC264DA BC `0x05476852`，双核 ID 分别为 `0x00b7c002` 和 `0x00c0c012`。RAM 单字写入、读回和恢复通过。`boards/tc264-pflash.cfg` 仅用于打过补丁的直连版，另允许 TC264D BC `0x05466052`，后者未实测。几何参数来自 TC26B iLLD 的 `IfxFlash_cfg.c`。

| 区域 | 非缓存地址 | 大小 | 逻辑扇区 |
| --- | --- | --- | --- |
| PF0 | `0xA0000000–0xA00FFFFF` | 1 MiB | 23 |
| PF1 | `0xA0100000–0xA027FFFF` | 1.5 MiB | 25 |

以下操作会复位、暂停并尝试恢复目标。仅连接一台下载器，确保板卡可安全复位。脚本执行两轮硬件空白校验和读取，不擦写 Flash。原始日志含固件，请妥善保管。

```bash
scripts/build-aurix.sh direct
python3 scripts/backup-tc264.py
```

结果保存到 `build/tc264-*/`。`map.json` 以字节记录各段长度。`BLANK` 表示控制器已确认整个扇区擦除，`DATA` 表示两次读回一致，`GAP` 表示细分到 32 字节仍无法读取。状态寄存器的错误位会累积，不能单独证明某一页为空。参见 [Infineon 对擦除页 ECC 的说明](https://community.infineon.com/t5/Knowledge-Base-Articles/AURIX-MCU-Reading-Erased-PFlash-and-DFlash/ta-p/360981)。

两次比对通过后只导出 `DATA` 段，保留非缓存地址。存在 `GAP` 时输出 `partial.hex` 并返回非零，不能作为完整恢复镜像。没有缺口时输出 `pflash.hex`。均不含 DFlash、UCB 或 ECC 位。

### PF1 实机测试范围

逐飞下载器和 TC264DA BC 上，使用 [pf1-test.S](../examples/tc264/pf1-test.S) 在 PF1 首个 16 KiB 扇区测试。先确认 PF1 为空，再写入 256 字节。复位后校验通过，调试器从 `0xA0100000` 启动 CPU0，停在 `0xA0100028`。`0x70000000` 和 `0x70000004` 分别读到 5050 和 `0x264D600D`。最后仅擦除 PF1 第 0 扇区，确认 PF1 为空并恢复原程序。测试不涉及 PF0 编程、完整固件更新或断电自启动。不要将 RAM 示例写入 Flash。

首次试验中整组校验曾把已编程的 PF1 误报为空。补丁改为逐逻辑扇区检查，并从同一次 FSR 读取判断忙状态和校验错误。复测时写入后和复位后均准确报告第 0 扇区非空，擦除后报告全空。旧版扫描结果需要用新版重新检查后再用于判断空白区域。

## TC264 RAM 示例

示例在 CPU0 上建立栈和 CSA，关闭 CPU0 与安全看门狗，使用 STM0 计时，推挽输出 **P33.6**。引脚取自 Infineon BlinkyLed 示例。先查原理图，确认该脚接 LED 且可以安全驱动。只在独立实验板上运行，复位和下载会中断现有程序并覆盖部分 RAM。示例不启动 CPU1、不配置 PLL，不包含上电启动头。实际闪烁周期取决于 STM 时钟。

实机检查通过后，在第一个终端启动直连版，替换 `SERIAL`。使用 TAS 时改用第二条命令并替换主机名。

```bash
tools/aurix/direct/bin/openocd -f board/infineon/tc264.cfg -c 'adapter serial SERIAL'
# TAS
tools/aurix/bin/openocd -f board/infineon/tc264.cfg -c 'tas-client host localhost 24817'
```

第二个终端打开 CPU0 的调试会话。

```bash
tools/aurix/bin/tricore-elf-gdb -nx build/blink/blink.elf
```

确认目标和引脚后，在 GDB 中逐条执行。若复位或加载失败，请停止并核对 TAS、芯片步进和板卡配置。

```gdb
target extended-remote localhost:3333
monitor reset halt
load
set $pc = 0x70100000
break blink
continue
set variable delay_ticks = 10000000
continue
```

`load` 写入 CPU0 PSPR `0x70100000` 和 DSPR `0x70000000`，断电后失效。请勿对该 ELF 使用 Flash 烧录命令。

## 在 CMake 中复用驱动

在采用本仓库交叉编译配置的工程中引入 `cmake/illd.cmake`。`ILLD_ROOT` 可指向现有的同版 iLLD 源码。源文件路径相对于 `src/<device>/BaseSw/iLLD/<device>/Tricore/`。

```cmake
include("${TRICORE_PACKAGE_ROOT}/cmake/illd.cmake")
add_tricore_illd(illd TC26B Port/Std/IfxPort.c _Impl/IfxPort_cfg.c
  Scu/Std/IfxScuWdt.c Stm/Std/IfxStm.c _Impl/IfxStm_cfg.c)
target_link_libraries(app PRIVATE illd)
```

省略文件列表时，`add_tricore_illd(illd TC26B)` 将外设、引脚映射、配置、标准接口、数学库和 BSP 编入 `libilld.a`，由应用自行提供启动、陷阱和中断表。仓库示例采用这一模式，生成 `build/blink/libilld.a`。链接器只保留示例用到的代码。使用其他模块时按需链接 C 库、数学库和编译器运行库。

模块检查 CPU 与 TC22A、TC23A、TC26B、TC27D、TC29B 的系列匹配。已编译的示例仅覆盖 TC26B。默认 `Ifx_Cfg.h` 来自对应 BaseFramework。自定义时用 `target_include_directories(illd BEFORE PUBLIC ...)` 让驱动和应用共享板级配置。显式列举源文件时按需加入模块依赖、引脚映射及 `_Impl` 文件。

# aurix CLI 与 MCP

## 安装与快速开始

图形界面用户可以直接使用 [TricoreKit](../desktop/README.md)。下面的 CLI 可独立安装，二者使用同一种工程格式、依赖缓存和本机调试服务。

面向 Apple Silicon Mac。准备 Xcode Command Line Tools（提供 `make`）和 Python 3.9+。预编译工具链的最低系统版本见 [README](../README.md)。从仓库根目录执行 `./install.sh`，或直接从 GitHub 安装。

```bash
curl -fsSL https://raw.githubusercontent.com/winterlzd/tricore-gcc-macos-arm64/main/install.sh | bash
```

脚本把 CLI、模板和配置安装到 `~/.local/share/aurix/`，无需 `sudo`。重复安装会更新 CLI 并保留依赖缓存。脚本根据 `$SHELL` 为 zsh 写入 `.zshrc`，为 bash 写入 `.bashrc` 和登录配置文件。新开终端即可使用；如需在当前窗口直接使用，执行 `export PATH="$HOME/.local/share/aurix/bin:$PATH"`。

```bash
aurix new my_project --board seekfree-tc264
cd my_project
aurix doctor --json
aurix list
aurix flash-map --device TC264DA
aurix build
aurix flash --dry-run
```

TricoreKit 和 `aurix build` 默认按逻辑 CPU 数量并行编译，无法检测时使用 4 路。可用 `CMAKE_BUILD_PARALLEL_LEVEL=4 aurix build` 限制并行任务数。

安装脚本显示 CLI 安装总进度。`aurix setup`、`aurix new` 和 `aurix build` 按需下载 SDK、CMake 和板级库。终端会按文件显示下载进度、字节数、速度及校验状态。服务器未返回文件大小时先显示已下载的字节数。可用 `--tui` 强制开启进度条，`--no-tui` 改为日志，`--events` 输出结构化事件。

下载的文件经 SHA-256 校验后保存在 `~/Library/Caches/aurix/`，多个工程和 TricoreKit 共用。若 TricoreKit 已准备好依赖，CLI 会直接复用。下载失败时不会创建工程目录，修复网络后可重试。缓存齐全后可离线新建和构建。

- [v1.2.1 SDK](https://github.com/winterlzd/tricore-gcc-macos-arm64/releases/download/v1.2.1/aurix-sdk-macos-arm64.tar.gz) 约 206 MiB，包含 TriCore GCC、TC2xx iLLD、OpenOCD、GDB 和 USB 工具，面向 Apple Silicon 和 macOS 13+。CLI 和 TricoreKit 共用 `sdk-v1.2.1-<SHA256 前 12 位>` 缓存，旧版本缓存可保留。
- 优先使用 `PATH` 中的 CMake 3.20+，缺少时下载 Kitware CMake 4.1.2。不会修改系统 CMake。
- 通用工程使用 `aurix new my_project --board tc264`，默认使用 iLLD 和 miniWiggler V3 配置。`seekfree-tc264` 和 `longqiu-tc264` 分别下载下文所列的逐飞或龙邱源码。只使用 iLLD 时加 `--no-board-library`。
- 单独执行 `aurix setup` 可提前准备 SDK 和 CMake。

执行 `aurix uninstall` 会停止调试服务，删除用户安装目录、依赖缓存、服务令牌、日志和脚本添加的 `PATH` 配置。已有项目、烧录备份、手动指定的库及仓库源码均保留。新开终端即可使用更新后的 `PATH`。

开发 CLI 时也可直接运行仓库的 `bin/aurix`。按 [AURIX 构建说明](AURIX.md) 准备好的本地工具和 iLLD 会优先使用。`scripts/build-aurix.sh all` 包含 CLI 链接和 USB 枚举工具，已有旧版开发环境可运行 `scripts/build-aurix.sh cli`。

所有普通命令支持 `--json`，成功时输出一个对象，失败返回非零并输出 `error`。进度写入 stderr。`aurix.json` 保存板型和板级库选择。无文件参数时 `flash`、`verify` 和调试符号命令默认使用当前目录的 `build/firmware.elf`。

## 工程目标

图形界面的“目标芯片”和 `aurix new --board` 使用同一份模板配置。

| 目标 | `--board` | 编译配置 | 支持范围 |
| --- | --- | --- | --- |
| TC264DA、TC264D | `tc264`、`tc264d` | `-mcpu=tc26xx`，TC26B iLLD 双核模板 | 构建、离线分析、在线烧录和调试，实测仅 TC264DA |
| TC22x、TC23x、TC277、TC297 | `tc22x`、`tc23x`、`tc277`、`tc297` | GCC 对应系列启动文件，TC22A、TC23A、TC27D、TC29B iLLD | 构建、离线分析、实验性调试与烧录，分别显示 1、1、3、3 核 |
| TC364、TC375 | `tc364`、`tc375` | `-mtc162`，自带 CPU0 最小启动代码和链接脚本 | 构建、离线分析、实验性调试与烧录，分别显示 2、3 核 |
| TC387 | `tc387` | `-mcpu=tc38xx`，GCC 启动文件 | 构建、离线分析、在线调试与烧录，显示 4 个应用核，已在龙邱 TC387QP 上验证 |
| TC397、TC4Dx | `tc397`、`tc4dx` | `-mcpu=tc39xx`、`-mcpu=tc4DAx`，GCC 启动文件 | 构建、离线分析、实验性调试与烧录，均显示 6 个应用核 |

以 TC375 为例，以下命令会生成 `build/firmware.elf`、`build/firmware.hex` 和链接映射，并分析固件涉及的地址和扇区。

```bash
aurix new demo375 --board tc375
cd demo375
aurix build
aurix flash --dry-run
```

TC387 和实验性目标的模板提供 CPU0 计数示例。TC3xx 和 TC4Dx 使用裸机 C。TC364、TC375 共用保守的 2 MiB PF0 和 48 KiB DSPR 链接区域，未配置 UCB、看门狗、中断向量或从核。工作台显示的系列总容量可能大于链接脚本使用的区域。离线分析检查镜像地址范围和重叠，不校验上电启动条件，也不生成擦写计划。移植到具体板卡前需核对料号、内存布局、启动代码与时钟设置。

## 逐飞 TC264DA 闪灯实测

2026-12-21，在 Apple Silicon Mac 上使用 `aurix` 创建逐飞工程、编译固件并通过 USB 写入片上程序 Flash。烧录成功后，现场观察到核心板 LED 持续闪烁，确认固件已在实板运行。

| 项目 | 本次实测配置 |
| --- | --- |
| 主机 | macOS 27.2.1（26B131），arm64 |
| 工具链 | `tricore1` SDK，TriCore GCC 13.4.1，TC26B iLLD，逐飞 GPIO 库 |
| 核心板 | `seekfree-tc264`，烧录备份记录的芯片 ID 为 `0x05476852`（TC264DA BC） |
| 下载器 | `DAS JDS TriBoard TC3XX V2.0`，USB `058b:0043`，逐飞配置 2 MHz |
| 固件 | `build/firmware.elf`，涉及 `PF0:S0` 和 `PF0:S1` |
| 闪灯程序 | CPU0 使用 STM0 定时，每 500 ms 调用 `gpio_toggle_level(P20_9)`，设计周期 1 秒。CPU1 空闲。 |

### 复现步骤

安装 CLI 后，在仓库根目录执行以下命令。默认模板使用调试变量演示双核运行，需将新工程的 `main.c` 换成[实测闪灯示例](../examples/tc264/seekfree-blink.c)。

```bash
aurix new tc264_blink --board seekfree-tc264
cp examples/tc264/seekfree-blink.c tc264_blink/main.c
cd tc264_blink
aurix list
aurix build
aurix flash --dry-run
```

**首次连接会复位开发板，烧录会覆盖原程序。** 先断开电机等执行器电源，确认 LED 引脚为 `P20_9`，并核对预演列出的扇区。若板型不同，请按原理图修改 `LED_PIN` 后重新编译和预演。确认可以写入后执行以下命令。

```bash
aurix flash
aurix reset
```

观察用户 LED 是否交替亮灭。本次确认了烧录和闪灯，未单独测量闪烁频率，也未验证断电重启或 TC264D 型号。

## 接板前

**首次连接会硬件复位，可能触发已有程序。请在独立实验板上操作，断开电机等执行器电源，保证供电稳定。** `list`、`doctor`、`flash-map`、`daemon start` 和普通 `flash --dry-run` 不连接目标。`probe`、`info` 和其他在线命令自动启动服务并复用连接。仅支持单个 `058b:0043` 直连下载器。切换下载器或工程前先停止服务。

`--adapter seekfree|longqiu|miniwiggler-v3|triboard` 选择通信参数，工程默认采用板型配置，工程外默认 `miniwiggler-v3`。同一 VID/PID 可对应不同产品，USB 名称仅供参考。逐飞 2 MHz 有历史实测，龙邱和 TriBoard 的 1 MHz 是试用值。TriBoard V3.5 曾出现 OSTATE 读取失败。

工程内在线操作使用 `aurix.json` 指定的目标。工程外首次连接其他系列时需显式指定型号，例如 `aurix debug --device TC375`。省略型号时首次连接使用 TC26x 双核配置，读取 SCU_CHIPID 和两个 CPU_ID，接受 TC264DA BC `0x05476852` 和 TC264D BC `0x05466052`。历史脚本验证过 TC264DA 的 RAM 和 PF1 S0 小段编程，CLI 的 PF0 烧录和运行结果见[逐飞 TC264DA 闪灯实测](#逐飞-tc264da-闪灯实测)。

实验性目标尚未实板验证。配置见 [profiles.py](../aurix/profiles.py)。TC2xx、TC3xx 检查 SCU_CHIPID 的系列字段，TC4Dx 检查 UCB_CHIPID 的产品字段，随后校验各应用核的 CPU_ID。这只能确认系列和内核类型，请另行核对具体料号、版本和板上固件。TC4Dx 不连接 CPUcs，Trap 使用 CPU0 HRA，复位状态读取 SMM_RSTSTAT。

### 多系列 PFlash 驱动

v1.2.0 SDK 的直连版 OpenOCD 已包含[多系列补丁](../patches/openocd-aurix-families.patch)，修复了 TC22x PF0、TC364 PF1 的布局检查和逐扇区空白检查。从源码运行时，先执行 `bash scripts/build-aurix.sh direct`，再使用仓库的 `bin/aurix`。升级时请在当前任务结束后执行 `aurix daemon stop`。对下表中的目标，在工程外每次在线访问 PFlash 都需传入 `--device`。

| 目标 | OpenOCD 驱动 | 应用 PFlash | 写入对齐 |
| --- | --- | --- | --- |
| TC22x、TC23x、TC277、TC297 | `tc2x_eflash` | 1、2、4、8 MiB，变长逻辑扇区 | 256 B |
| TC364、TC375、TC387、TC397 | `tc3x_eflash` | 4、6、10、16 MiB，TC364 的 `0x80200000` 至 `0x80300000` 左闭右开区间不可用 | 256 B |
| TC4Dx eFlash | `tc4x_eflash` | 20 MiB，P00 至 P51 共 12 个 Bank | 512 B |

表中的 TC2xx、TC3xx 驱动核对 `FSIZE`，TC4Dx 依赖产品标识与固定的 20 MiB 布局，无法从 CHIPID 独立验证容量。操作前逐项比对 OpenOCD 的 Bank、扇区偏移与大小。TC3xx 拒绝写入受保护或保护状态未知的目标扇区。TC2xx、TC4Dx 驱动不提供逐扇区保护状态，写保护由芯片执行，不尝试解除。在线预演和校验也会探测 Bank。TC3xx 驱动可能改变看门狗及 SMU 状态，TC2xx、TC3xx 的辅助程序会使用 CPU0 暂存 RAM。操作后建议复位。不要依赖调试前的运行上下文。

在 TC375 工程中可先运行 `aurix status` 查看探头，再在确认允许复位的情况下运行 `aurix flash --dry-run --live`。`aurix flash` 会实际改写 PFlash。TC3xx 和 TC4Dx 不写 UCB，校验通过不能保证上电启动，板上启动配置必须与固件入口匹配。

```bash
aurix probe
aurix info --json
aurix backup --output ../private-backups
aurix flash --dry-run --live
```

## 容量与终端进度

`aurix status` 只枚举 USB、加载芯片配置并查询已存在的会话，不主动启动服务或连接芯片。未连接时显示所选型号的标称容量。`aurix capacity` 会连接、暂停应用核并做硬件空白检查，显示各 Bank 的非空扇区总容量。非空扇区可能只用了几页，这个数字无法直接换算成已写入字节数。

交互式终端默认显示无需输入的进度条。`aurix flash --tui` 强制启用，`aurix flash --no-tui` 输出普通日志。重定向 stderr 或使用 `--json` 时默认关闭动态刷新。扫描按检查过的扇区容量计数，写入以读回通过的字节计数，最终校验按涉及的 32 字节页计数。每个阶段独立计数，进度达到 100% 仅表示该阶段完成。烧录结果包含固件有效数据量、PFlash 容量与计划写入量。

程序接入可使用 `aurix build --events` 或 `aurix flash --events`，stdout 每行一个 JSON 对象。`progress` 是日志文本或包含 `phase`、`done`、`total`、`detail`、`device`、`image_bytes`、`capacity_bytes` 的对象。`total` 为 0 表示没有字节进度。最后一行包含 `result` 或 `error`。`--events`、`--json`、`--tui`、`--no-tui` 互斥。升级后若有旧调试服务，请在操作完成后执行 `aurix daemon stop`。

## 烧录与备份

下列命令为独立示例。`flash` 默认执行写入，`erase` 会清除指定扇区。在线预演、备份、校验、擦写都会暂停应用核并保持暂停。操作时请断开外部 GDB。确认运行安全后用 `aurix reset` 重新启动。

```bash
aurix flash firmware.hex --dry-run
aurix flash firmware.elf --dry-run
aurix flash firmware.bin --address 0xA0100000 --dry-run
aurix flash firmware.s19 --dry-run
aurix flash
aurix verify firmware.hex
aurix erase --bank PF1 --sector 0 --dry-run
aurix erase --bank PF1 --sector 0
```

- ELF 通过本仓库的 objcopy 按节加载地址导出。HEX 和 S19 检查记录长度、校验和与终止记录。BIN 必须指定地址。缓存别名 `0x80000000` 规范到 `0xA0000000`。仅允许目标的应用 PFlash，拒绝重叠、RAM、DFlash、UCB、地址空洞和越界。TC2xx 写入 BMHD0 时校验标识与 CRC。禁止单独擦除首个 PFlash 扇区。
- 离线预演给出涉及和保留的扇区，TC264 额外显示镜像页及空白时的写入范围。在线 `--dry-run --live` 双读后显示实际擦除与写入计划。非空扇区改动时合并旧数据并整扇区恢复。空白扇区按对应驱动的突发写入长度补零，未涉及的突发块保持擦除。每块写后读回，最后按固件有效字节再校验。
- 写后读回、最终校验和独立 `verify` 都按连续地址合并读取，每次最多 1 KiB，跳过镜像中的整页空洞。连续 1 KiB 的校验只需一次 OpenOCD 读取，数据不匹配时仍定位到 32 字节页。总耗时还取决于双读、擦写和调试器速度。
- 默认备份保存在 `build/backups/pflash-*/`。`backup` 扫描整个 PFlash，自动备份只覆盖此次涉及的扇区。`map.json` 标明已擦除扇区、数据范围和缺口。`pflash.hex` 只含数据，不含 ECC 位，重新写入它不会清除清单中的空白区域。备份可能含敏感固件，应移出可清理的构建目录妥善保存。
- 仅硬件空白检查通过的扇区可跳过读取。非空扇区读取失败时缩小到 32 字节。两次扫描不一致直接失败，稳定缺口生成 `partial.hex` 并阻止擦写。混有无法读取的空白页时也会中止。断电或中断写入可能损坏固件，无自动回滚。

## 调试

```bash
aurix daemon start
aurix daemon status
aurix debug
aurix reset --halt
aurix break main
aurix unbreak main
aurix continue
aurix halt
aurix regs --json
aurix read 0x70000000 256
aurix variable motor_speed
aurix watch motor_speed
aurix unwatch motor_speed
aurix step
aurix backtrace
aurix trap
aurix reset-reason
aurix run
aurix daemon stop
```

`aurix locate 0x80000020 --elf build/firmware.elf` 使用本地调试符号将程序地址解析为函数、文件和行号，无需连接目标。`unbreak` 和 `unwatch` 按符号地址移除硬件断点和写观察点，需使用设置时的 ELF。

`debug` 保持 OpenOCD 常驻，CPU0 GDB 地址为 `127.0.0.1:3333`，可在 VS Code 安装 C/C++ 扩展后选择生成的 `cppdbg` 配置。`debug` 本身不下载程序。`run` 和 `continue` 恢复 CPU0。硬件断点、写观察点和变量读取按 ELF 静态符号解析，可覆盖 `--elf`。`backtrace` 使用批处理 GDB，需独占 CPU0 GDB 连接，展开质量取决于符号和 GDB 支持。`trap` 给出 CPU0 故障寄存器线索，`reset-reason` 解码当前复位标志，初次连接可能改变复位记录。

## Agent 接入

本地 stdio 使用 `aurix mcp`。HTTP 使用 `aurix daemon start` 后的 `http://127.0.0.1:7290/mcp`，支持无状态 Streamable HTTP JSON 响应。请求头 `Authorization: Bearer <token>`，令牌在 `~/.aurix/token`。仅授权可信本机客户端，持有令牌者可读写开发板。HTTP 相对路径从服务启动目录解析，`daemon status` 显示目录。stdio 和 CLI 从调用目录解析。GDB 端口为本机独立调试接口，未使用 MCP 令牌。

```bash
curl -sS http://127.0.0.1:7290/mcp \
  -H "Authorization: Bearer $(cat ~/.aurix/token)" \
  -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

| 类别 | MCP 工具 |
|---|---|
| 设备 | `device_list`、`device_probe` |
| 固件 | `flash_plan`、`flash_program`、`flash_verify`、`flash_backup` |
| 调试 | `debug_attach`、`debug_halt`、`debug_resume`、`debug_breakpoint`、`debug_step`、`debug_backtrace` |
| 数据与诊断 | `memory_read`、`register_read`、`variable_read`、`trap_analyze`、`reset_reason` |

地址使用 JSON 整数。`flash_plan` 仅在 `live: true` 时接板，`flash_program` 要求 `confirm: true`。客户端先调用 `initialize` 和 `tools/list` 获取参数定义。

## 模板和外部库

`seekfree-tc264`、`longqiu-tc264` 共用 TC26B 官方 iLLD 工程。检查板上晶振是否为 **20 MHz**，默认 PLL 目标 **200 MHz**。模板采用 BMHD0 内部启动模式，入口 `0x80000020`，CRC32 按六个大端字计算并校验反码。两个 CPU 各有栈、ISP 和 CSA，CPU0 初始化数据区与时钟并启动 CPU1。两个心跳变量和 `motor_speed` 供调试，无外设输出。开发模板禁用看门狗和中断，256 个中断入口和 8 个 Trap 入口默认进入 `fault`。实际控制应用应提供处理程序、看门狗策略及板级安全初始化。

外部源码不随仓库分发。新项目默认使用所选板型对应的缓存库。可用以下任一参数为本次构建指定本地源码，覆盖自动选择。旧工程未设置 `library` 时保留原来的 CMake 库选择。库已在默认大小写不敏感的 macOS 文件系统编译验证。CMake 缓存路径，切换回纯 iLLD 时使用新的构建目录。

```bash
aurix build --seekfree-root /path/to/Seekfree_TC264_Opensource_Library
aurix build --longqiu-driver /path/to/Driver
```

- [逐飞社区镜像](https://github.com/3156840672/Seekfree_TC264_Opensource_Library/tree/d268f610bbfd8e32e1a40124c7a81fbe24da86d9) 使用 `libraries/zf_driver/zf_driver_gpio.c` 与 `zf_common/zf_common_fifo.c`。
- [龙邱社区镜像](https://github.com/czc13611858691/LQ_TC264DA/tree/0ec20cd424a3b55b59c586810e3b3418aef8e0b5/02_Src/1_LQ_TC264DA_TestGPIO_LED/src/AppSw/Tricore/Driver) 使用 `LQ_GPIO.h` 引脚定义和本项目的 `PIN_InitConfig`、`PIN_Read`、`PIN_Write`、`PIN_Dir`、`PIN_Reverse` 适配。未移植外部中断、摄像头和电机驱动。

## 数据与验证

设备和下载器描述采用 YAML 1.2 的 JSON 子集。`python3 scripts/extract-tc26b.py` 从固定版本 iLLD 提取 RAM、看门狗和 PFlash。`python3 scripts/extract-flash-maps.py` 从本地 TC2x、联网固定版本 TC3x 与 TC4x iLLD 提取参考图。`aurix flash-map --device TC375` 等离线图使用家族配置，具体料号容量可能不同。各型号的工程与硬件支持见[工程目标](#工程目标)。

```bash
python3 -m unittest discover -s tests -v
python3 scripts/verify-aurix.py
```

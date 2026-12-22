# TricoreKit

原生 SwiftUI 桌面工具，适用于 Apple Silicon Mac 上的 AURIX TC2xx、TC3xx 和 TC4xx 开发。界面跟随系统明暗模式，在 macOS 26 及以上使用 Liquid Glass。打开系统“降低透明度”时，窗口改用实色背景。应用内置 Python 后端，无需安装 `aurix` 命令。只使用命令行的用户可直接安装 [aurix CLI](../docs/AURIX-CLI.md)。

## 运行

在 macOS 26 或更新版本上，[下载应用](https://github.com/winterlzd/tricore-gcc-macos-arm64/releases/download/v1.1.0/TricoreKit-macos-arm64.zip) 并解压，将 `TricoreKit.app` 移到“应用程序”后打开。从源码构建时，在仓库根目录执行以下命令。

```bash
./desktop/build-app.sh
open desktop/dist/TricoreKit.app
```

构建脚本还会生成 `desktop/dist/TricoreKit-macos-arm64.zip`。应用使用本地临时签名，未做 Apple 公证。首次打开可能需在“系统设置 → 隐私与安全性”中确认。构建需要 Swift 6 和含 Liquid Glass API 的 macOS 26+ SDK，运行后端需要 Python 3.9+ 和 Xcode Command Line Tools。窗口级材质会模糊背后的桌面和其他窗口，工具栏和弹出菜单使用系统玻璃效果。

应用首次启动会检查工具链。如果缺少 SDK 或 CMake，会弹窗询问是否下载。选择“下载并准备”后可查看当前文件、进度、速度、SHA-256 校验和解压状态。选择“稍后”可先浏览工作台，创建或编译工程时会再次提示。下载失败可直接重试。SDK 和 CMake 缓存在 `~/Library/Caches/aurix/`。若已安装 CLI，两者会复用缓存、工程和本机调试服务。使用旧版本服务时，先完成当前任务，再点“停止服务”。更新应用或更换调试器前也请先停止服务。

## 新建工程

按 `⌘N`，选择目标芯片。窗口会显示编译参数、驱动库和可用操作。TC264DA 可继续选择通用、逐飞或龙邱开发板。TC264D 使用通用模板。

TC22x、TC23x、TC277、TC297、TC364、TC375、TC387、TC397、TC4Dx 支持生成 CMake 工程、编译 ELF 和 HEX、查看地址范围与涉及扇区。工作台按系列参考布局显示容量。具体料号的可用容量、上电启动、时钟和看门狗配置需按板卡核对。详见[工程目标](../docs/AURIX-CLI.md#工程目标)。

## 五个页面

以下涉及实机的操作仅向 TC264DA 和 TC264D 开放。TC264D 尚未上板验证。

| 页面 | 操作 |
| --- | --- |
| 工作台 | 每两秒刷新 USB、现有会话、CPU0/CPU1 状态和所选固件文件的变化。任务期间让出设备访问权。可选择型号和调试器配置。 |
| 工程管理 | 按目标芯片创建工程，打开已有工程、切换最近工程，在默认编辑器打开源文件。默认使用 TC264DA、20 MHz 晶振、iLLD。 |
| 编译构建 | 调用 CMake 与 TriCore GCC，显示实时构建日志、错误和警告。已有 CMake 工程需遵循 `aurix build` 的输出约定，生成 `build/firmware.elf`。只构建可信工程。 |
| 固件烧录 | 选择或拖入 ELF、HEX、BIN、S19，BIN 需填写起始地址。支持离线预演、在线差异预演、完整备份、独立校验、写后复位。写入时显示读回已通过的字节数和平均写入速度。 |
| 调试 | CPU0 暂停、继续、单步，芯片复位，寄存器快照和变化高亮，内存读取，符号断点、写观察点、全局变量、调用栈、Trap 与复位原因。提供两核状态显示。 |

工作台的 PFlash 总容量来自目标型号配置，固件有效数据来自镜像解析。选择“检查扇区”后显示硬件空白检查的时间及非空逻辑扇区的总容量。部分写入也会计入整个扇区。扇区条按各 Bank 内的实际大小绘制，悬停可以查看扇区号和容量。

**首次连接会复位芯片，可能启动已有程序。** 打开应用和离线预演不会主动连接目标。在线预演、扇区检查、备份、校验和烧录会暂停双核。请先断开外部 GDB，确认外设安全且供电稳定。普通烧录默认保持暂停，勾选复位选项或使用 `⌘R` 才会在校验通过后复位运行。烧录前自动备份涉及的扇区，有工程时默认保存到 `build/backups`，独立烧录时保存到 `~/Documents/TricoreKit/Backups`。断电和中断写入可能导致固件损坏。

调试时应选择匹配目标程序的 ELF。读取寄存器时使用 ELF 的调试信息解析 PC，能解析时显示函数、文件和行号。变量以十六进制原始字节显示。CPU0 的 GDB 端点为 `127.0.0.1:3333`。关闭窗口后调试服务可继续运行，使用“停止服务”显式断开。

## 快捷键

| 快捷键 | 操作 |
| --- | --- |
| `⌘N` / `⌘O` | 新建 / 打开工程 |
| `⌘B` | 编译构建 |
| `⌘U` | 选择固件 |
| `⌘R` | 确认后编译、烧录、校验并复位运行 |
| `⌘D` | 进入调试页面 |
| `⇧⌘R` | 刷新设备状态 |

## 开发与测试

```bash
swift run --package-path desktop -Xlinker -platform_version -Xlinker macos -Xlinker 14.0 -Xlinker "$(xcrun --show-sdk-version)"
swift test --package-path desktop
python3 -m unittest discover -s tests
TRICOREKIT_SNAPSHOTS="$PWD/build/previews" swift test --package-path desktop --filter renderPages
```

SwiftPM 开发模式直接使用仓库内的 `bin/aurix`。上述链接参数保证应用按当前 SDK 启用系统外观，打包脚本会自动设置并检查。可选的渲染测试只捕获应用自己的视图，支持用 `TRICOREKIT_PROJECT` 指定已编译的工程目录以展示真实离线预演结果。

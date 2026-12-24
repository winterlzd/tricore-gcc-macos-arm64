# Apple Silicon 搭載 Mac 向け TriCore GCC

[简体中文](README.md) · [English](README.en.md) · **日本語**

Apple Silicon 搭載 Mac でネイティブに動作する arm64 版 TriCore GCC です。

[NoMore201/tricore-gcc-toolchain](https://github.com/NoMore201/tricore-gcc-toolchain) をベースに、ビルド済みツールチェーン、ビルド用パッチ、ホストライブラリ、検証スクリプトを提供します。Infineon からは独立したコミュニティプロジェクトです。

2026 年 12 月 21 日に Apple Silicon 搭載 Mac で Infineon AURIX TC264DA 向けのプロジェクト作成、クロスコンパイル、USB 経由の書き込みを行い、Seekfree（逐飛）のボードで LED が点滅し続けることを確認しました。[実機検証の記録と再現手順](docs/AURIX-CLI.md#逐飞-tc264da-闪灯实测) · [LED 点滅のソースコード](examples/tc264/seekfree-blink.c)

## TricoreKit と aurix CLI

[TricoreKit v1.3.0 をダウンロード](https://github.com/winterlzd/tricore-gcc-macos-arm64/releases/download/v1.3.0/TricoreKit-macos-arm64.zip) · [単体 CLI](https://github.com/winterlzd/tricore-gcc-macos-arm64/releases/download/v1.3.0/aurix-cli.tar.gz) · [ツールチェーンとチェックサム](https://github.com/winterlzd/tricore-gcc-macos-arm64/releases/tag/v1.3.0)

TricoreKit は macOS 26 以降に対応するネイティブのデスクトップアプリです。展開してアプリを開き、初回起動時に「ダウンロードして設定」を選ぶとツールチェーンをインストールできます。`⌘N` で新規プロジェクトを作成し、`⌘O` で既存のプロジェクトを開きます。TricoreKit と CLI はプロジェクト、依存関係のキャッシュ、ローカルのデバッグサービスを共有します。[TricoreKit の使い方](desktop/README.md) · [aurix CLI の単体インストール](#aurix-cli-のインストール)

v1.3.0 ではボード別サンプル、シリアル通信、マルチコアデバッグが加わりました。14 種類のボード設定で TC2xx、TC3xx、TC4xx の計 11 のデバイスまたはシリーズに対応します。基本的なデバッグと PFlash への書き込みは以前の版で TC264DA と龍邱 TC387QP の実機で確認済みです。TC264D は実機検証待ちで、残る 8 ターゲットの実機接続機能は実験段階です。[ターゲット別の設定、ドライバーのバージョン、起動時の制約](docs/AURIX-CLI.md#工程目标)

## TricoreKit の画面

**ダッシュボード**。プロジェクトを開くと、対象チップ、デバッガー、各コアの接続状態を確認できます。`⌘B` でビルドし、「現在のファームウェア」から書き込みパネルを開けます。

![TC264DA のデュアルコア構成、2.5 MiB の PFlash レイアウト、Blink プロジェクトの firmware.elf を表示するダークモードの画面](docs/screenshots/dashboard.png)

**オフライン確認**。ボードを接続せずに、ELF、HEX、BIN、S19 の各イメージが使用するセクターを確認できます。画像の TC264DA の例では有効データが 13.04 KiB あり、`PF0:S0` と `PF0:S1` が青く表示されています。実際の消去・書き込み範囲を確認するには、実機を接続してプレビューを実行します。

![PF0 の先頭 2 セクターにファームウェアが配置され、PF1 は未使用であることを示すオフラインプレビュー](docs/screenshots/flash-preview.png)

**言語、外観、開発設定**。`⌘,` を押すと、簡体字中国語、英語、日本語から表示言語を選べます。外観はライト、ダーク、システム設定に合わせる、のいずれかを選べます。前回のプロジェクトの復元、デバイスの更新間隔、並列ビルド数の設定や、共有キャッシュの管理も行えます。[設定ガイド](desktop/README.md#设置)

![簡体字中国語、起動時のプロジェクト復元、2 秒間隔の更新、自動並列ビルドを表示するライトモードの設定画面](docs/screenshots/settings.png)

## aurix CLI のインストール

macOS 13 以降の Apple Silicon 搭載 Mac に Xcode Command Line Tools と Python 3.9 以降を用意し、ターミナルで次のコマンドを実行します。リポジトリのクローンや `sudo` は不要です。

```bash
curl -fsSL https://raw.githubusercontent.com/winterlzd/tricore-gcc-macos-arm64/main/install.sh | bash
```

インストーラーは zsh または bash の `PATH` に `aurix` を追加します。新しいターミナルを開いて、[最初のプロジェクトを作成してビルド](#aurix-のデバッグと周辺機器開発)できます。初回のプロジェクト作成時に必要なツールチェーンとライブラリがダウンロードされます。`aurix status` でターゲット設定、PFlash の容量、接続状態を確認できます。書き込み中はターミナルに各工程の進捗が表示されます。

## 現行リリースと対応範囲

| 項目 | 現行リリースの内容 |
| --- | --- |
| コンパイラ | TriCore GCC / G++ 13.4.1、ターゲットは `tricore-elf` |
| ホスト | Apple Silicon / arm64 |
| macOS の要件 | TricoreKit は macOS 26 以降。aurix CLI、GCC、SDK の最小デプロイメントターゲットは macOS 13.0。 |
| 検証済みターゲット | `-mcpu=tc26xx`、TC1.6.1 向けランタイムを使用 |
| C++ ランタイム | デフォルト ABI と `tc161` 向けを収録。その他の ABI での利用は保証の対象外。 |
| ターゲットライブラリ | Newlib、libgcc、libstdc++ を `tools/tricore/` に収録 |
| ホストの依存ライブラリ | GMP 6.3.0、MPFR 4.2.2、MPC 1.4.1、ISL 0.28 を同梱 |
| オプション | [AURIX のデバッグツールと iLLD](docs/AURIX.md)。ポータブル GCC パッケージとは別にビルド。 |
| パッケージ対象外 | QEMU、Infineon TAS Server |

ビルド済みツールチェーンの使用に Homebrew は不要です。CMake や Ninja などのビルドツールは、プロジェクトに応じて用意してください。

GUI と CLI は [v1.3.0 SDK](https://github.com/winterlzd/tricore-gcc-macos-arm64/releases/download/v1.3.0/aurix-sdk-macos-arm64.tar.gz) を共有し、バージョンと SHA-256 ごとにキャッシュします。ツールチェーンは前版と同じで、デバッグサービスのプロトコルは 4 に更新されました。更新前に実行中の処理を終え、旧バージョンのデバッグサービスを停止してください。リリース前のテストは macOS 27.3.1 で実施しました。macOS 13 を搭載した実機での検証は未実施です。

## クイックスタート

ポータブルツールチェーンをダウンロードして展開します。`tricore/` のディレクトリ構造と実行権限を保持してください。

```bash
source "/path/to/tricore/env.sh"
tricore-elf-gcc --version
tricore-elf-gcc -mcpu=tc26xx -O2 -c main.c -o main.o
```

現在の作業ディレクトリにあるツールチェーンを使う場合は、次のように実行します。

```bash
source ./tools/tricore/env.sh
tricore-elf-gcc --version
```

`env.sh` は bash と zsh に対応しています。コンパイラを絶対パスで直接実行することもできます。内部コンパイラ、ヘッダー、ランタイムライブラリを利用できるよう、コピーする際は `tools/tricore/` 全体をコピーしてください。`DYLD_LIBRARY_PATH`、`GCC_EXEC_PREFIX`、`LIBRARY_PATH` の設定は不要です。

## CMake プロジェクトで使う

`cmake/tricore-toolchain.cmake` は既定でリポジトリ内の `tools/tricore/` を参照します。インストール先や CPU を明示的に指定することもできます。

```bash
cmake -S /path/to/project -B /path/to/build \
  -DCMAKE_TOOLCHAIN_FILE=/path/to/repo/cmake/tricore-toolchain.cmake \
  -DTRICORE_TOOLCHAIN_ROOT=/path/to/tricore \
  -DTRICORE_CPU=tc26xx
cmake --build /path/to/build
```

リポジトリには [TC264 の RAM 実行サンプル](examples/tc264) があります。他のファームウェアには対象デバイスに合ったスタートアップコード、チップ設定、メモリレイアウトを用意してください。ツールチェーンのパスを変更した場合は、新しい CMake ビルドディレクトリを使用してコンパイラのパスを再検出させてください。

## AURIX のデバッグと周辺機器開発

[aurix CLI のインストール](#aurix-cli-のインストール)後は、任意の作業ディレクトリで Seekfree TC264 向けプロジェクトを作成してビルドし、書き込みをオフラインでプレビューできます。[常駐デバッグサービスと MCP の使い方](docs/AURIX-CLI.md)

```bash
aurix new my_project --board seekfree-tc264
cd my_project
aurix doctor
aurix build
aurix flash --dry-run
```

`aurix new` は SDK と選択したボードのライブラリを取得し、必要に応じて CMake もダウンロードします。依存関係は `~/Library/Caches/aurix/` に保存され、同じボード向けにプロジェクトを作成するときに再利用されます。Longqiu のボードには `--board longqiu-tc264` を指定してください。`aurix uninstall` は CLI、キャッシュ、インストーラーが追加した `PATH` の設定を削除します。プロジェクトファイルは保持されます。

aurix v1.3.0 では `--example` でボード別サンプルを作成できます。

```bash
aurix new blink --board seekfree-tc264 --example blink
aurix new uart --board longqiu-tc387 --example uart
cd uart
aurix build
aurix flash --dry-run
aurix disassemble main
```

[ボード別サンプル](docs/AURIX-CLI.md#板级示例) は `blink`、`gpio`、`uart`、`stm`、`pwm`、`adc`、`can`、`multicore` の 8 種類です。シングルコアの TC22x と TC23x では最初の 7 種類を利用できます。PWM はソフトウェア制御、CAN は内部ループバックです。開発用サンプルはオフラインでビルドを確認済みで、実機検証は未実施です。実行前に `board.h`、`target.cmake`、ブート設定を回路図と照合してください。

TricoreKit では ⌘N でサンプルを選択し、⌘K で[シリアル通信](desktop/README.md#串口助手)、⌘D でコア別のデバッグ画面を開きます。UART サンプルの波形を表示するには、115200 8N1 と Seekfree Float32 を選択し、CH1 に `1.5` を送ります。Watch 式の評価とバックトレースは選択中のコアを停止します。旧サービスを使用中の場合は、デバッグを終了してから `aurix daemon stop` を実行してください。

miniWiggler の初回接続時にボードがリセットされます。接続前にモーターなどのアクチュエーターの電源を切ってください。上記のコマンドでは書き込みのオフラインプレビューを行います。[Seekfree TC264DA の LED 点滅サンプルの書き込み手順](docs/AURIX-CLI.md#逐飞-tc264da-闪灯实测)

Apple Silicon 上で tricore-oss OpenOCD、TriCore GDB、USB 検出ツールをソースからビルドし、既存の GCC で Infineon iLLD TC26B のサンプルをコンパイルできます。

```bash
brew install make autoconf automake libtool pkgconf texinfo gmp mpfr libusb libftdi hidapi cmake
scripts/build-aurix.sh
python3 scripts/verify-aurix.py
```

TAS が不要な miniWiggler の USB 直接接続版と、tricore-oss の TAS クライアント版を提供します。TC264 では既定で RAM を使ってデバッグします。USB 直接接続版では、PFlash の検出、セクターのブランクチェック、読み出し可能なページのエクスポートも行えます。TC264DA の実機で、PF1 の先頭セクターへの 256 バイトのプログラムの書き込み、照合、デバッガーからの起動、セクター消去を確認しました。[対応ボード、接続前の確認事項、GDB コマンド、検証範囲](docs/AURIX.md)

## 可搬性と検証

GMP、MPFR、MPC、ISL は `tools/tricore/lib/host/` に収録されています。`cc1`、`cc1plus`、`lto1`、`tricore-elf-lto-dump` と 4 つの動的ライブラリは、同梱の依存ライブラリを相対パス `@loader_path` で参照します。変更した Mach-O ファイルにはアドホック署名を付与しています。実行時の依存ライブラリは、ツールチェーン内または macOS のシステムから読み込まれます。

Python 3 と macOS の `otool`、`codesign` が使える環境で検証を実行します。

```bash
python3 scripts/verify-portable.py tools/tricore
```

C のコンパイルとリンク、C++17 のコンパイルと最小構成でのリンク、LTO、静的アーカイブの作成、HEX/BIN への出力を確認しました。生成された ELF は TC1.6.1 向けで、未解決シンボルはありません。空白と中国語の文字を含むパスにツールチェーンを移動し、Homebrew、元のツールチェーンのボリューム、元のプロジェクトディレクトリへの読み取りアクセスを遮断し、コンパイラ関連の環境変数を解除した状態でも検証しました。[検証結果](docs/VALIDATION.json)

公開記録のパスは正規化されています。実際のバイナリのハッシュは `PORTABLE-MANIFEST.json` に記録されています。`gcc -v` に表示されるビルド時のパスは当時の設定を記録したものです。ツールとターゲットライブラリは現在のインストール先から検索されます。

別の物理 Mac での可搬性の検証は未実施です。検証スクリプトはコンパイルとリンクを確認するためのテスト用 ELF を生成します。TC264DA の実機でのデバッグ結果は [AURIX ドキュメント](docs/AURIX.md)を参照してください。

## ソースからビルド

[TricoreKit のビルドと起動手順](desktop/README.md#运行)と[ツールチェーンのビルド手順](docs/BUILDING.md)を参照してください。`sources.lock.json` はツールチェーンを構成する 3 つのソースツリーのコミットを固定し、4 つのホストライブラリのバージョン、URL、チェックサムを記録しています。リリースにはコンポーネントごとのアップストリームのソースアーカイブが含まれ、対応するパッチはリリースタグの `patches/` にあります。[ソースの入手と検証方法](sources/README.md)

## ライセンスとソースコードの提供

プロジェクト独自のスクリプト、設定、ドキュメントには [MIT ライセンス](LICENSE)が適用されます。GCC、binutils、ランタイムライブラリ、パッチ、その他のサードパーティーコンポーネントには、それぞれのライセンスが適用されます。GCC のソースパッチは変更元ファイルのライセンスに従い、libstdc++ のパッチに適用されるランタイムライブラリ例外も保持されます。各コンポーネントの著作権表示とライセンスは `licenses/` にあり、ポータブルバイナリにも同梱されています。[サードパーティーライセンス情報](THIRD_PARTY_NOTICES.md)

GPL または LGPL のバイナリを公開配布する際は、対応するソースコードとビルド・パッケージングに必要な資料をあわせて提供してください。`sources/`、`patches/`、スクリプト、ビルドレシピは現行リリースに対応しています。サードパーティーのソースコードを提供する際は、各コンポーネントのソースアーカイブを使用してください。[ソースの配布元とダウンロード手順](sources/README.md)

公式資料。[GNU GPL FAQ](https://www.gnu.org/licenses/gpl-faq.en.html#DistributeExtendedBinary) · [LGPLv3](https://www.gnu.org/licenses/lgpl-3.0.html) · [GCC Runtime Library Exception](https://www.gnu.org/licenses/gcc-exception-3.1.html)

## GitHub リリース

Git リポジトリでは README、ライセンス、バージョン固定情報、パッチ、スクリプト、設定を管理しています。バイナリとサードパーティーのソースアーカイブは、同じ GitHub リリースに添付されます。`tools/tricore/`、`sources/*.tar.*`、自動生成されたソースやビルドディレクトリは `.gitignore` で除外しています。[リリース手順と添付ファイルの一覧](docs/RELEASING.md)

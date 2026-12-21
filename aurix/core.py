import json
import plistlib
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools/aurix"
OCD = TOOLS / "direct/bin/openocd"
USB = TOOLS / "bin/aurix-usb"
GDB = TOOLS / "bin/tricore-elf-gdb"
PREFIX = str(ROOT / "tools/tricore/bin/tricore-elf-")


def load(path):
    return json.loads(path.read_text())  # JSON is a subset of YAML 1.2


def profiles(folder):
    return {p.stem: load(p) for p in (ROOT / folder).glob("*.yaml")}


ADAPTERS = profiles("adapters")
BOARDS = profiles("boards")
DEVICES = {}
MAPS = {}
for path in (ROOT / "devices").glob("*/*.yaml"):
    device = load(path)
    if device.get("reference_only"):
        for bank in device["pflash"]:
            for kind in ("logical", "physical"):
                bank[kind] = [
                    size for count, size in bank[kind + "_runs"] for _ in range(count)
                ]
        MAPS[device["name"]] = device
    if "chip_id" in device:
        layout = device["layout"]
        device.update(load(path.with_name(layout + ".yaml")))
        device.update(load(path.with_name(layout + "-common.yaml")))
        DEVICES[device["name"]] = device
        MAPS[device["name"]] = device


def command(args, **kwargs):
    result = subprocess.run(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        **kwargs,
    )
    if result.returncode:
        raise RuntimeError(result.stdout[-3000:] or f"{args[0]} failed")
    return result.stdout.strip()


def adapters():
    result = []
    for line in command([USB]).splitlines():
        if line.startswith("bus "):
            _, bus, _, address, usb, name = line.split(maxsplit=5)
            result.append(
                dict(
                    bus=bus,
                    address=address,
                    usb=usb,
                    name=name,
                    profiles=[k for k, v in ADAPTERS.items() if v["usb"] == usb],
                )
            )
    # macOS exposes the product without claiming either FTDI interface.
    probes = [d for d in result if d["usb"] == "058b:0043"]
    if len(probes) == 1 and shutil.which("ioreg"):
        try:
            nodes = plistlib.loads(
                subprocess.check_output(["ioreg", "-a", "-p", "IOUSB", "-l"], timeout=5)
            )
            while nodes:
                node = nodes.pop()
                nodes.extend(node.get("IORegistryEntryChildren", []))
                if node.get("idVendor") == 0x058B and node.get("idProduct") == 0x43:
                    probes[0]["name"] = (
                        node.get("USB Product Name") or probes[0]["name"]
                    )
                    break
        except (OSError, subprocess.SubprocessError, plistlib.InvalidFileException):
            pass
    return result


def doctor():
    paths = dict(
        openocd=OCD,
        usb=USB,
        gdb=GDB,
        gcc=PREFIX + "gcc",
        objcopy=PREFIX + "objcopy",
        nm=PREFIX + "nm",
        cmake=shutil.which("cmake"),
        illd=ROOT / "build/illd/src/TC26B",
    )
    return dict(
        tools={k: str(p) if p and Path(p).exists() else None for k, p in paths.items()},
        adapters=adapters() if USB.exists() else [],
        devices=sorted(DEVICES),
        offline_maps=sorted(MAPS),
    )


def new(path, board):
    path = path.resolve()
    config = BOARDS[board]
    shutil.copytree(ROOT / "templates" / config["template"], path)
    (path / "aurix.json").write_text(json.dumps(dict(board=board), indent=2) + "\n")
    (path / ".vscode").mkdir()
    launch = dict(
        name="AURIX CPU0 (aurix debug)",
        type="cppdbg",
        request="launch",
        program="${workspaceFolder}/build/firmware.elf",
        cwd="${workspaceFolder}",
        MIMode="gdb",
        miDebuggerPath=str(GDB),
        miDebuggerServerAddress="127.0.0.1:3333",
        launchCompleteCommand="None",
        hardwareBreakpoints={"require": True},
    )
    (path / ".vscode/launch.json").write_text(
        json.dumps(dict(version="0.2.0", configurations=[launch]), indent=2) + "\n"
    )
    (path / ".gitignore").write_text("build/\n")
    return dict(project=str(path), board=board, **config)


def build(seekfree=None, longqiu=None):
    options = []
    if seekfree or longqiu:
        options = [
            f"-DSEEKFREE_ROOT={seekfree.resolve(strict=True) if seekfree else ''}",
            f"-DLONGQIU_DRIVER={longqiu.resolve(strict=True) if longqiu else ''}",
        ]
    command(
        [
            "cmake",
            "-S",
            ".",
            "-B",
            "build",
            f"-DCMAKE_TOOLCHAIN_FILE={ROOT}/cmake/tricore-toolchain.cmake",
            *options,
        ]
    )
    log = command(["cmake", "--build", "build", "--parallel", "6"])
    return dict(
        elf=str(Path("build/firmware.elf").resolve(strict=True)),
        log=log.splitlines()[-5:],
    )

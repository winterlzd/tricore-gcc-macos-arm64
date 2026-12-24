import json
import os
import plistlib
import shutil
import subprocess
from pathlib import Path
from string import Template

from . import packages
from .install import APP, CACHE
from .packages import ROOT, sdk_path
from .profiles import PROFILES

OCD = ROOT / "driver/direct/bin/openocd"
if not OCD.is_file():
    OCD = sdk_path("tools/aurix/direct/bin/openocd")
USB = sdk_path("tools/aurix/bin/aurix-usb")
GDB = sdk_path("tools/aurix/bin/tricore-elf-gdb")
TRICORE = sdk_path("tools/tricore")
ILLD = sdk_path("build/illd")
PREFIX = str(TRICORE / "bin/tricore-elf-")


def load(path):
    return json.loads(path.read_text())  # JSON is a subset of YAML 1.2


def profiles(folder):
    return {p.stem: load(p) for p in (ROOT / folder).glob("*.yaml")}


ADAPTERS = profiles("adapters")
BOARDS = profiles("boards")
EXAMPLES = ("blink", "gpio", "uart", "stm", "pwm", "adc", "can", "multicore")
DEVICES = {}  # Exact CHIPID profiles with a PFlash driver
MAPS = {}
for path in (ROOT / "devices").glob("*/*.yaml"):
    device = load(path)
    if device.get("reference_only"):
        if device["name"] in PROFILES:
            device["experimental"] = not device.get("verified")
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


DEBUG_DEVICES = DEVICES | {
    name: dict(
        MAPS[name],
        cores=profile.cores,
        driver=profile.driver,
        burst=profile.burst,
        page=32,
    )
    for name, profile in PROFILES.items()
}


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
            root = plistlib.loads(
                subprocess.check_output(["ioreg", "-a", "-p", "IOUSB", "-l"], timeout=5)
            )
            # ioreg can return a single registry dictionary or a list of roots.
            nodes = root if isinstance(root, list) else [root]
            while nodes:
                node = nodes.pop()
                if not isinstance(node, dict):
                    continue
                children = node.get("IORegistryEntryChildren")
                if isinstance(children, list):
                    nodes.extend(children)
                if node.get("idVendor") == 0x058B and node.get("idProduct") == 0x43:
                    name = node.get("USB Product Name")
                    if isinstance(name, str) and name:
                        probes[0]["name"] = name
                    break
        except (OSError, subprocess.SubprocessError, plistlib.InvalidFileException):
            pass
    return result


def examples(board):
    single = len(DEBUG_DEVICES[board["device"]]["cores"]) == 1
    return [e for e in EXAMPLES if e != "multicore" or not single]


def doctor():
    paths = dict(
        openocd=OCD,
        usb=USB,
        gdb=GDB,
        gcc=PREFIX + "gcc",
        objcopy=PREFIX + "objcopy",
        objdump=PREFIX + "objdump",
        nm=PREFIX + "nm",
        cmake=packages.cmake(),
        illd=ILLD / "src/TC26B",
    )
    return dict(
        tools={k: str(p) if p and Path(p).exists() else None for k, p in paths.items()},
        adapters=adapters() if USB.exists() else [],
        devices=sorted(DEBUG_DEVICES),
        flash_devices=sorted(DEBUG_DEVICES),
        experimental_devices=sorted(
            name for name, device in DEBUG_DEVICES.items() if device.get("experimental")
        ),
        boards={key: dict(board, examples=examples(board)) for key, board in BOARDS.items()},
        profiles=ADAPTERS,
        offline_maps=sorted(MAPS),
    )


def create_example(path, board, config, example):
    device = config["device"]
    generation = device[2]
    family = config.get("illd") or ("TC26B" if generation == "2" else MAPS[device]["family"])
    source = ROOT / "templates/examples"
    shutil.copytree(source / "common", path)
    shutil.copyfile(source / (example + ".c"), path / "main.c")
    (path / "target.cmake").write_text(
        f'set(TRICORE_CPU "{config.get("cpu", "tc26xx")}" CACHE STRING "TriCore CPU")\n'
        f'set(AURIX_DEVICE "{device}")\nset(ILLD_DEVICE "{family}")\n'
        f'set(GENERATION {generation})\nset(EXAMPLE {example})\n'
        f'set(XTAL_HZ {config.get("xtal_hz", 25000000 if generation == "4" else 20000000)})\n'
        f'set(PIN_PACKAGE "{config.get("pin_package", "")}")\n'
    )
    uart = config.get("uart", {"index": 0, "tx": "P14.0", "rx": "P14.1", "select": 0, "alt": 2})
    pins = {"led": config.get("led", "P20.9"), "button": config.get("button", "P02.0"),
            "tx": uart["tx"], "rx": uart["rx"]}
    values = dict(board=board, **uart)
    for name, pin in pins.items():
        values[name + "_port"], values[name + "_pin"] = pin.split(".")
    header = path / "board.h"
    header.write_text(Template(header.read_text()).substitute(values))


def new(path, board, progress=lambda msg: None, board_library=True, example=None):
    if path.exists() or path.is_symlink():
        raise FileExistsError(f"Project already exists: {path}")
    path = path.resolve()
    if any(path.is_relative_to(folder.resolve()) for folder in (APP, CACHE)):
        raise ValueError("Create projects outside the aurix installation and cache")
    config = BOARDS[board]
    library = config.get("library") if board_library else None
    metadata = {"board": board, "library": library}
    if example is not None:
        if example not in examples(config):
            raise ValueError(f"Unsupported example {example} for {board}: {', '.join(examples(config))}")
        metadata["example"] = example
        packages.prepare(library, progress, config["device"][2])
        create_example(path, board, config, example)
    else:
        packages.prepare(library, progress)
        shutil.copytree(ROOT / "templates" / config["template"], path)
    (path / "aurix.json").write_text(json.dumps(metadata, indent=2) + "\n")
    (path / ".gitignore").write_text("build/\n")
    result = {**config, "project": str(path), **metadata}
    if not example and config["device"] not in DEVICES:
        # Keep the CPU selection in the project for standalone CMake builds too.
        (path / "target.cmake").write_text(
            f'set(TRICORE_CPU "{config["cpu"]}" CACHE STRING "TriCore CPU")\n'
            f'set(AURIX_DEVICE "{config["device"]}")\n'
            f'set(ILLD_DEVICE "{config.get("illd", "")}")\n'
        )
        if config["cpu"] == "tc162":
            shutil.copytree(ROOT / "templates/tc162", path, dirs_exist_ok=True)
    if config["device"] not in DEBUG_DEVICES:
        return result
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
    return result


def build(seekfree=None, longqiu=None, progress=lambda msg: None, stream=False):
    project = Path("aurix.json")
    metadata = load(project) if project.is_file() else {}
    library = metadata.get("library") if not (seekfree or longqiu) else None
    generation = BOARDS[metadata["board"]]["device"][2] if metadata.get("example") else None
    cmake, folder = packages.prepare(library, progress, generation)
    illd = packages.illd_folder(generation) if generation in packages.ILLD_ARCHIVES else ILLD
    if library == "seekfree":
        seekfree = folder
    elif library == "longqiu":
        longqiu = folder
    options = []
    if seekfree or longqiu:
        options = [
            f"-DSEEKFREE_ROOT={seekfree.resolve(strict=True) if seekfree else ''}",
            f"-DLONGQIU_DRIVER={longqiu.resolve(strict=True) if longqiu else ''}",
        ]
    configure = [
        cmake,
        "-S",
        ".",
        "-B",
        "build",
        f"-DCMAKE_TOOLCHAIN_FILE={ROOT}/cmake/tricore-toolchain.cmake",
        f"-DTRICORE_TOOLCHAIN_ROOT={TRICORE}",
        f"-DILLD_ROOT={illd}",
        *options,
    ]
    compile_args = [cmake, "--build", "build"]
    if not os.environ.get("CMAKE_BUILD_PARALLEL_LEVEL"):
        compile_args.extend(["--parallel", str(os.cpu_count() or 4)])
    if stream:
        for args in (configure, compile_args):
            tail = []
            with subprocess.Popen(
                args,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="replace",
            ) as process:
                for line in process.stdout:
                    progress(line.rstrip())
                    tail = tail[-4:] + [line.rstrip()]
            if process.returncode:
                raise RuntimeError(f"CMake exited with {process.returncode}")
    else:
        command(configure)
        tail = command(compile_args).splitlines()[-5:]
    return dict(
        elf=str(Path("build/firmware.elf").resolve(strict=True)),
        log=tail,
    )

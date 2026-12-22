import argparse
import json
import os
import sys
from pathlib import Path

from . import core, daemon, install, mcp
from .flash import geometry
from .service import prepare
from .terminal import Terminal, event, size


class Parser(argparse.ArgumentParser):
    def error(self, message):
        if {"--json", "--events"}.intersection(sys.argv[1:]):
            raise ValueError(message)
        super().error(message)


def parser():
    cli = Parser(
        prog="aurix",
        description="AURIX development tools. Hardware access on TC264 only. First attach resets the board.",
    )
    output = cli.add_mutually_exclusive_group()
    output.add_argument(
        "--json",
        action="store_true",
        help="machine-readable output (also accepted after command)",
    )
    output.add_argument(
        "--events", action="store_true", help="stream NDJSON progress and result"
    )
    output.add_argument(
        "--tui", action="store_true", help="show non-interactive progress bars"
    )
    output.add_argument(
        "--no-tui", action="store_true", help="plain line-based progress"
    )
    sub = cli.add_subparsers(dest="op", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--device", choices=core.DEVICES)
    common.add_argument("--adapter", choices=core.ADAPTERS)
    inspectable = argparse.ArgumentParser(add_help=False)
    inspectable.add_argument("--device", choices=core.MAPS)
    inspectable.add_argument("--adapter", choices=core.ADAPTERS)
    for name in ("list", "doctor", "mcp"):
        sub.add_parser(name)
    sub.add_parser("setup", help="prepare the SDK and CMake without creating a project")
    locate = sub.add_parser(
        "locate", help="resolve a program counter using local ELF symbols"
    )
    locate.add_argument("address", type=lambda s: int(s, 0))
    locate.add_argument("--elf", type=Path, default=Path("build/firmware.elf"))
    sub.add_parser(
        "status",
        parents=[inspectable],
        help="USB, capacity and existing session, without attaching",
    )
    sub.add_parser(
        "capacity", parents=[common], help="check occupied PFlash sectors (halts CPUs)"
    )
    sub.add_parser(
        "uninstall", help="Remove the user installation, cache and PATH entries"
    )
    vendor = sub.add_parser("build").add_mutually_exclusive_group()
    vendor.add_argument("--seekfree-root", type=Path)
    vendor.add_argument("--longqiu-driver", type=Path)
    sub.add_parser("daemon").add_argument(
        "action", choices=["start", "status", "stop", "serve"]
    )
    new = sub.add_parser("new")
    new.add_argument("path", type=Path)
    new.add_argument("--board", choices=core.BOARDS, required=True)
    new.add_argument("--no-board-library", action="store_true", help="Use iLLD only")
    for name in (
        "probe",
        "info",
        "flash",
        "verify",
        "erase",
        "backup",
        "debug",
        "halt",
        "run",
        "reset",
        "regs",
        "backtrace",
        "read",
        "break",
        "watch",
        "unbreak",
        "unwatch",
        "step",
        "continue",
        "variable",
        "trap",
        "reset-reason",
    ):
        p = sub.add_parser(name, parents=[inspectable if name == "flash" else common])
        if name in ("flash", "verify", "backup", "erase"):
            p.epilog = "Progress: --tui for a progress bar, --no-tui for logs, --events for NDJSON."
        if name in ("flash", "verify"):
            p.add_argument("file", nargs="?")
            p.add_argument("--address", type=lambda s: int(s, 0))
        if name in ("flash", "erase", "backup"):
            p.add_argument("--output", help="parent directory for backups")
        if name in ("flash", "erase"):
            p.add_argument("--dry-run", action="store_true")
        if name == "flash":
            p.add_argument(
                "--live",
                action="store_true",
                help="compare on device during dry-run (halts CPUs)",
            )
        if name == "erase":
            p.add_argument("--bank", choices=["PF0", "PF1"], required=True)
            p.add_argument("--sector", type=int, required=True)
        if name == "reset":
            p.add_argument("--halt", action="store_true")
        if name == "read":
            p.add_argument("address", type=lambda s: int(s, 0))
            p.add_argument("length", type=lambda s: int(s, 0))
        if name in ("break", "watch", "unbreak", "unwatch", "variable", "backtrace"):
            p.add_argument("--elf")
            if name != "backtrace":
                p.add_argument("symbol")
    sub.add_parser("flash-map").add_argument("--device", choices=core.MAPS)
    return cli


def dispatch(op, args, progress):
    if args.get("live") and not args.get("dry_run"):
        raise ValueError("--live requires --dry-run")
    if op == "doctor":
        return core.doctor()
    if op == "locate":
        if not 0 <= args["address"] <= 0xFFFFFFFF:
            raise ValueError("Expected a 32-bit program counter")
        lines = core.command(
            [
                core.PREFIX + "addr2line",
                "-f",
                "-e",
                args["elf"].resolve(strict=True),
                hex(args["address"]),
            ]
        ).splitlines()
        if len(lines) != 2 or lines[1].startswith("??"):
            raise ValueError("No source location found for this address")
        return {"function": lines[0], "location": lines[1]}
    if op == "setup":
        core.packages.prepare(None, progress)
        return core.doctor()
    if op == "status":
        config = prepare(op, args, Path.cwd())
        selected = core.MAPS[config["device"] or "TC264DA"]
        if selected.get("reference_only"):
            adapters, status = [], {"running": False}
        else:
            adapters = core.adapters() if core.USB.exists() else []
            status = daemon.manage(
                "status", monitor=any(a["usb"] == "058b:0043" for a in adapters)
            )
        return dict(
            device=selected["name"],
            adapter=config["adapter"],
            adapters=adapters,
            banks=selected["pflash"],
            reference_only=selected.get("reference_only", False),
            cores=selected.get("cores", []),
            ram=selected.get("ram", {}),
            daemon=status,
        )
    if op == "uninstall":
        return install.uninstall()
    if op == "new":
        return core.new(
            args["path"], args["board"], progress, not args["no_board_library"]
        )
    if op == "build":
        return core.build(
            args["seekfree_root"],
            args["longqiu_driver"],
            progress,
            args.get("events", False),
        )
    if op == "daemon":
        return (
            daemon.serve()
            if args["action"] == "serve"
            else daemon.manage(args["action"])
        )
    if op == "mcp":
        return mcp.stdio(daemon.execute)
    if op == "flash-map":
        d = core.MAPS[prepare(op, args, Path.cwd())["device"] or "TC264DA"]
        return dict(
            device=d["name"],
            family=d["family"],
            reference_only=d.get("reference_only", False),
            sectors=[
                dict(
                    name=f"{d['pflash'][s.bank]['name']}:S{s.index}",
                    start=hex(s.start),
                    size=s.size,
                )
                for s in geometry(d)
            ],
        )
    return daemon.execute(op, args, progress)


def display(op, data):
    if op in ("probe", "info", "debug"):
        print("AURIX Device Information\n")
        print(f"Adapter      {data['product']} ({data['adapter']})")
        print(
            f"Transport    {data['transport']}\nSpeed        {data['speed_khz'] / 1000:g} MHz\n"
        )
        print(
            f"Device       {data['name']}\nRevision     {data['revision']}\nChip ID      {data['chip_id']}\n"
        )
        for cpu in data["cores"]:
            print(f"{cpu['name']:12} {cpu['architecture']}")
        print(
            f"\nPFlash       {sum(b['size'] for b in data['pflash']) / 1048576:g} MiB"
        )
        for b in data["pflash"]:
            print(
                f"{b['name']:12} {b['size'] / 1048576:.1f} MiB   {b['sectors']} sectors"
            )
        print("Connection   OK\nGDB         ", data["gdb"])
    elif op == "flash-map":
        if data["reference_only"]:
            print(data["family"], "family map only, product variant unverified")
        for s in data["sectors"]:
            print(f"{s['name']:8} {s['start']}  {s['size'] // 1024:3} KiB")
    elif op == "list":
        if not data["adapters"]:
            print("No Infineon or FTDI USB adapters found.")
        for adapter in data["adapters"]:
            print(
                f"{adapter['bus']}:{adapter['address']}  {adapter['usb']}  {adapter['name']}"
            )
    elif op in ("status", "capacity"):
        if data.get("reference_only"):
            print("Offline family reference only")
        print(f"{data['device']}  PFlash {size(sum(b['size'] for b in data['banks']))}")
        for bank in data["banks"]:
            occupied = (
                f"  nonblank sectors {size(bank['occupied_bytes'])}"
                if "occupied_bytes" in bank
                else ""
            )
            print(f"{bank['name']:12} {size(bank['size'])}{occupied}")
        if op == "status" and not data.get("reference_only"):
            display("list", data)
            if data["daemon"].get("monitor_error"):
                print("Monitor", data["daemon"]["monitor_error"])
            target = data["daemon"].get("target")
            if target:
                print(target["device"], target["chip_id"], *target["states"])
    elif op in ("flash", "verify", "backup", "erase"):
        if data.get("reference_only"):
            print("Offline family reference only. Hardware access disabled.")
        print(f"{data['device']}  {data['mode']}  {data['image_bytes']} image bytes")
        if "capacity_bytes" in data:
            print(
                f"{'PFlash':18} {size(data['image_bytes'])} / {size(data['capacity_bytes'])} (image / capacity)"
            )
        if "write_bytes" in data:
            print(f"{'write plan':18} {size(data['write_bytes'])}")
        for key in ("touched", "possible_erase", "erase", "preserve"):
            if key in data:
                groups = []
                for item in data[key]:
                    bank, index = item.split(":S")
                    if (
                        groups
                        and groups[-1][0] == bank
                        and groups[-1][2] + 1 == int(index)
                    ):
                        groups[-1][2] = int(index)
                    else:
                        groups.append([bank, int(index), int(index)])
                print(
                    f"{key:18}",
                    ", ".join(
                        f"{b}:S{a}" + (f"–S{z}" if z != a else "") for b, a, z in groups
                    )
                    or "none",
                )
        for key in ("image_pages", "image_ranges", "blank_write_pages", "write_pages"):
            for a, b in data.get(key, []):
                print(f"{key:18} [{a}, {b})")
        for key in ("backup", "verified", "seconds"):
            if key in data:
                print(f"{key:18} {data[key]}")
    else:
        for key, value in data.items():
            print(f"{key:18} {value}")


def main():
    argv = sys.argv[1:]
    flags = {"--json", "--events", "--tui", "--no-tui"}
    machine = "--json" in argv
    events = "--events" in argv
    tty = sys.stderr.isatty() and os.environ.get("TERM") != "dumb"
    tui = "--tui" in argv or (tty and not machine and "--no-tui" not in argv)
    progress = Terminal("events" if events else "tui" if tui else "plain")
    cli = parser()
    try:
        args = vars(
            cli.parse_args(
                [a for a in argv if a in flags] + [a for a in argv if a not in flags]
            )
        )
        op = args.pop("op")
        try:
            result = dispatch(op, args, progress)
        finally:
            progress.finish()
        if result is not None:
            if events:
                event(result=result)
            elif machine:
                print(json.dumps(result, ensure_ascii=False))
            else:
                display(op, result)
    except Exception as exc:
        if machine or events:
            print(json.dumps(dict(error=str(exc)), ensure_ascii=False))
        else:
            print("aurix:", exc, file=sys.stderr)
        raise SystemExit(1)

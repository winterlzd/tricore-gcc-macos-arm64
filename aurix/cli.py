import argparse
import json
import sys
from pathlib import Path

from . import core, daemon, install, mcp
from .flash import geometry
from .service import prepare


class Parser(argparse.ArgumentParser):
    def error(self, message):
        if "--json" in sys.argv[1:]:
            raise ValueError(message)
        super().error(message)


def parser():
    cli = Parser(
        prog="aurix",
        description="TC264 development tools. First attach resets the board.",
    )
    cli.add_argument(
        "--json",
        action="store_true",
        help="machine-readable output (also accepted after command)",
    )
    sub = cli.add_subparsers(dest="op", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--device", choices=core.DEVICES)
    common.add_argument("--adapter", choices=core.ADAPTERS)
    for name in ("list", "doctor", "mcp"):
        sub.add_parser(name)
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
        "step",
        "continue",
        "variable",
        "trap",
        "reset-reason",
    ):
        p = sub.add_parser(name, parents=[common])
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
        if name in ("break", "watch", "variable", "backtrace"):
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
    if op == "uninstall":
        return install.uninstall()
    if op == "new":
        return core.new(
            args["path"], args["board"], progress, not args["no_board_library"]
        )
    if op == "build":
        return core.build(args["seekfree_root"], args["longqiu_driver"], progress)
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
    elif op in ("flash", "verify", "backup", "erase"):
        print(f"{data['device']}  {data['mode']}  {data['image_bytes']} image bytes")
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
        for key in ("image_pages", "blank_write_pages", "write_pages"):
            for a, b in data.get(key, []):
                print(f"{key:18} [{a}, {b})")
        for key in ("backup", "verified", "seconds"):
            if key in data:
                print(f"{key:18} {data[key]}")
    else:
        for key, value in data.items():
            print(f"{key:18} {value}")


def main():
    machine = "--json" in sys.argv[1:]
    cli = parser()
    try:
        args = vars(cli.parse_args([a for a in sys.argv[1:] if a != "--json"]))
        op = args.pop("op")
        result = dispatch(op, args, lambda msg: print(msg, file=sys.stderr, flush=True))
        if result is not None:
            if machine:
                print(json.dumps(result, ensure_ascii=False))
            else:
                display(op, result)
    except Exception as exc:
        if machine:
            print(json.dumps(dict(error=str(exc)), ensure_ascii=False))
        else:
            print("aurix:", exc, file=sys.stderr)
        raise SystemExit(1)

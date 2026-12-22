"""One OpenOCD process per session. Private Tcl pipe, CPU0 GDB on loopback."""

import os
import select
import subprocess
import tempfile
from pathlib import Path

from .core import ADAPTERS, DEVICES, GDB, OCD, PREFIX, ROOT, adapters, command


class Target:
    def __init__(self, adapter):
        self.adapter = adapter
        profile = ADAPTERS[adapter]
        matches = [a for a in adapters() if a["usb"] == profile["usb"]]
        if len(matches) != 1:
            raise ValueError("Connect exactly one miniWiggler JDS (058b:0043)")
        self.product = matches[0]["name"]
        self.log = tempfile.TemporaryFile()
        (config,) = {d["cfg"] for d in DEVICES.values()}
        self.proc = subprocess.Popen(
            [
                OCD,
                "-f",
                ROOT / config,
                "-c",
                f"adapter speed {profile['khz']}; bindto 127.0.0.1; tcl port pipe; telnet port disabled; gdb port 3333; "
                "set ::clients 0; foreach t {tc26x.cpu0 tc26x.cpu1} {"
                "$t configure -event gdb-attach {incr ::clients; halt 1000}; "
                "$t configure -event gdb-detach {incr ::clients -1}}; init",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self.log,
            bufsize=0,
        )
        try:
            self.identify()
        except Exception:
            self.close()
            raise

    def close(self):
        self.proc.stdin.close()
        try:
            self.proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.proc.stdout.close()
        self.log.close()

    def call(self, script):
        # Only internal commands with validated numeric arguments reach Jim Tcl.
        request = "set rc [catch {" + script + '} msg]; format "%d:%s" $rc $msg\x1a'
        self.proc.stdin.write(request.encode())
        raw = bytearray()
        while not raw.endswith(b"\x1a"):
            if not select.select([self.proc.stdout], [], [], 180)[0]:
                self.proc.kill()
                raise TimeoutError("OpenOCD timeout, check target before retrying")
            chunk = os.read(self.proc.stdout.fileno(), 65536)
            if not chunk:
                self.log.seek(0)
                raise RuntimeError(self.log.read().decode(errors="replace")[-1600:])
            raw.extend(chunk)
        code, _, result = raw[:-1].decode(errors="replace").partition(":")
        if code != "0":
            raise RuntimeError(result or f"OpenOCD failed: {script[:80]}")
        return result.strip()

    def words(self, addr, n=1):
        values = [int(x, 0) for x in self.call(f"read_memory {addr:#x} 32 {n}").split()]
        if len(values) != n:
            raise ValueError("Short memory read")
        return values

    def identify(self):
        chip = self.words(0xF0036140)[0]
        found = next(
            (d for d in DEVICES.values() if int(d["chip_id"], 0) == chip), None
        )
        if not found:
            raise ValueError(f"Unsupported CHIPID {chip:#010x}")
        self.device = found
        ids = [self.words(a)[0] for a in (0xF881FE18, 0xF883FE18)]
        if any(
            v & 0xFFFF00 != int(c["signature"], 0) for v, c in zip(ids, found["cores"])
        ):
            raise ValueError("CPU signature mismatch")
        return dict(
            adapter=self.adapter,
            product=self.product,
            transport="IFX DAP",
            speed_khz=ADAPTERS[self.adapter]["khz"],
            cpu_ids=[f"{i:#010x}" for i in ids],
            connection="OK",
            **found,
        )

    def halt_all(self):
        if self.call("set ::clients") != "0":
            raise RuntimeError("Disconnect GDB before PFlash access")
        for core in (1, 0):
            self.call(f"targets tc26x.cpu{core}; halt; wait_halt 3000")
        self.identify()

    def snapshot(self):
        # Only for an existing session. No target selection, reset or memory read.
        states = self.call(
            "list [string trim [tc26x.cpu0 curstate]] [string trim [tc26x.cpu1 curstate]]"
        ).split()
        if len(states) != 2:
            raise RuntimeError("Incomplete CPU status")
        return dict(
            device=self.device["name"],
            chip_id=self.device["chip_id"],
            adapter=self.adapter,
            product=self.product,
            states=states,
            speed_khz=ADAPTERS[self.adapter]["khz"],
        )

    def check_stopped(self):
        if (
            self.call(
                "list $::clients [string trim [tc26x.cpu0 curstate]] [string trim [tc26x.cpu1 curstate]]"
            )
            != "0 halted halted"
        ):
            raise RuntimeError(
                "GDB connected or target resumed during PFlash operation"
            )


def symbol(elf, name):
    for line in command(
        [PREFIX + "nm", "-S", "--defined-only", Path(elf).resolve(strict=True)]
    ).splitlines():
        fields = line.split()
        if len(fields) >= 3 and fields[-1] == name:
            return int(fields[0], 16), int(fields[1], 16) if len(fields) == 4 else 0
    raise ValueError(f"Symbol not found: {name}")


def debug(t, op, args):
    if op == "regs":
        names = ["pc", "psw", "pcx", "lcx", "fcx", "icr"] + [
            f"{p}{n}" for p in "ad" for n in range(16)
        ]
        words = t.call("get_reg {" + " ".join(names) + "}").split()
        registers = dict(zip(words[::2], words[1::2]))
        if set(registers) != set(names):
            raise RuntimeError("Incomplete register read. Halt CPU0 first.")
        return registers
    if op in ("info", "probe", "debug"):
        return dict(gdb="127.0.0.1:3333", **t.identify())
    if op == "read":
        a, n = args["address"], args["length"]
        if not 0 < n <= 4096 or a < 0 or a + n > 2**32:
            raise ValueError("Invalid read (1..4096 bytes)")
        start = a & ~3
        data = b"".join(
            x.to_bytes(4, "little") for x in t.words(start, (n + a - start + 3) // 4)
        )
        return dict(address=hex(a), data=data[a - start : a - start + n].hex(" "))
    if op == "reset-reason":
        status = t.words(0xF0036050)[0]
        bits = {
            0: "ESR0",
            1: "ESR1",
            3: "SMU",
            4: "SW",
            5: "STM0",
            6: "STM1",
            7: "STM2",
            16: "PORST",
            18: "CB0",
            19: "CB1",
            20: "CB3",
            23: "EVR13",
            24: "EVR33",
            25: "SWD",
        }
        return dict(
            RSTSTAT=hex(status), flags=[v for i, v in bits.items() if status & 1 << i]
        )
    if op == "trap":
        dstr, pstr, addr = [t.words(x)[0] for x in (0xF8819010, 0xF8819200, 0xF881901C)]
        return dict(
            DSTR=hex(dstr),
            PSTR=hex(pstr),
            DEADD=hex(addr),
            evidence=[
                s for s, v in [("data access", dstr), ("instruction fetch", pstr)] if v
            ],
        )
    if op in ("break", "watch", "unbreak", "unwatch", "variable"):
        addr, size = symbol(args["elf"], args["symbol"])
        if op == "variable":
            return debug(t, "read", dict(address=addr, length=size))
        if op == "watch" and size not in (1, 2, 4, 8):
            raise ValueError("Expected a 1/2/4/8-byte symbol")
        t.call(
            {
                "break": f"bp {addr:#x} 2 hw",
                "watch": f"wp {addr:#x} {size} w",
                "unbreak": f"rbp {addr:#x}",
                "unwatch": f"rwp {addr:#x}",
            }[op]
        )
        return dict(symbol=args["symbol"], address=hex(addr))
    if op == "backtrace":
        return dict(
            frames=command(
                [
                    GDB,
                    "-nx",
                    "-batch",
                    "-iex",
                    "set auto-load off",
                    Path(args["elf"]).resolve(strict=True),
                    "-ex",
                    "target remote 127.0.0.1:3333",
                    "-ex",
                    "bt",
                    "-ex",
                    "disconnect",
                ],
                timeout=20,
            )
        )
    cmd = {
        "halt": "halt",
        "run": "resume",
        "continue": "resume",
        "step": "step",
        "reset": "reset halt" if args.get("halt") else "reset run",
    }[op]
    return dict(command=cmd, output=t.call(cmd), state=t.call("tc26x.cpu0 curstate"))

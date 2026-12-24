"""One OpenOCD process per session. Private Tcl pipe, per-core GDB on loopback."""

import os
import re
import select
import subprocess
import tempfile
import time
from pathlib import Path

from .core import (
    ADAPTERS,
    DEBUG_DEVICES,
    DEVICES,
    GDB,
    OCD,
    PREFIX,
    ROOT,
    adapters,
    command,
)
from .profiles import BASES, PROFILES

GDB_PORT = 3333

# IfxAsclin_reg(def).h and IfxPort_reg(def).h. Exclude destructive reads.
ASCLIN_FIELDS = {
    "BITCON": {"PRESCALER": (0, 12), "OVERSAMPLING": (16, 4), "SAMPLEPOINT": (24, 4), "SM": (31, 1)},
    "FRAMECON": {"IDLE": (6, 3), "STOP": (9, 3), "LEAD": (12, 3), "MODE": (16, 2),
                 "MSB": (28, 1), "CEN": (29, 1), "PEN": (30, 1), "ODD": (31, 1)},
}
PORT_OUT = {
    "2": {"P02": 0xF003A200, "P10": 0xF003B000, "P20": 0xF003C000, "P22": 0xF003C200},
    "3": {"P02": 0xF003A200, "P10": 0xF003AA00, "P20": 0xF003B400, "P22": 0xF003B600},
    "4": {"P02": 0xF003A820, "P10": 0xF003C820, "P20": 0xF003F020, "P22": 0xF003F820},
}


def peripherals(device):
    generation = device[2]
    tc4 = generation == "4"
    registers = {}
    for index in ((0,) if device in ("TC22x", "TC23x") else (0, 2)):
        address = 0xF46C010C + index * 0x200 if tc4 else 0xF0000614 + index * 0x100
        for reg, fields in ASCLIN_FIELDS.items():
            registers[f"ASCLIN{index}_{reg}"] = (address + (4 if reg == "FRAMECON" else 0), fields)
    pins = {f"P{i}": (i, 1) for i in range(16)}
    for port, address in PORT_OUT[generation].items():
        registers[port + "_OUT"] = (address, pins)
        registers[port + "_IN"] = (address + (4 if tc4 else 0x24), pins)
    return registers


def disassemble(elf, location):
    path = Path(elf).resolve(strict=True)
    if re.fullmatch(r"0[xX][0-9a-fA-F]{1,8}", location):
        start, size = int(location, 16), 256
    else:
        start, size = symbol(path, location)
    end = min(start + min(size or 256, 4096), 2**32)
    output = command([PREFIX + "objdump", "-d", f"--start-address={start:#x}",
                      f"--stop-address={end:#x}", path], timeout=15)
    lines = output.splitlines()
    if not any(re.match(r"\s*[0-9a-f]+:\s", line) for line in lines):
        raise ValueError("No executable code at this location")
    return dict(output="\n".join(lines[2:]).strip())


def validate_debug(op, args, device):
    count = len(DEBUG_DEVICES[device]["cores"])
    core = args.get("core", 0)
    if type(core) is not int or not 0 <= core < count:
        raise ValueError(f"Expected --core 0..{count - 1}")
    if op == "evaluate":
        expression = args["expression"]
        # Permit comparisons but reject assignments and increment/decrement before attach.
        if (not re.fullmatch(r"[a-zA-Z0-9_.$ ()\[\]+*/%&|^~<>!=-]{1,200}", expression)
                or not expression.strip() or re.search(r"\+\+|--|(?<![<>=!])=(?!=)|<<=|>>=", expression)):
            raise ValueError("Expected one read-only Watch expression")
    if op == "peripheral" and args["register"] not in peripherals(device):
        raise ValueError("Unsupported peripheral register")


class Target:
    requested = None
    profile = None
    targets = ("tc26x.cpu0", "tc26x.cpu1")

    def __init__(self, adapter, device=None):
        self.adapter = adapter
        self.requested = device
        self.profile = PROFILES.get(device)
        if self.profile:
            self.targets = self.profile.targets
            config = ["-c", self.profile.config(DEBUG_DEVICES[device]["pflash"])]
        else:
            config = ["-f", ROOT / DEVICES[device or "TC264DA"]["cfg"]]
        profile = ADAPTERS[adapter]
        matches = [a for a in adapters() if a["usb"] == profile["usb"]]
        if len(matches) != 1:
            raise ValueError("Connect exactly one miniWiggler JDS (058b:0043)")
        self.product = matches[0]["name"]
        self.log = tempfile.TemporaryFile()
        self.proc = subprocess.Popen(
            [
                OCD,
                *config,
                "-c",
                (
                    f"adapter speed {profile['khz']}; bindto 127.0.0.1; tcl port pipe; telnet port disabled; gdb port {GDB_PORT}; "
                    "set ::clients 0; foreach t [target names] {"
                    "$t configure -event gdb-attach {incr ::clients; halt 1000}; "
                    "$t configure -event gdb-detach {incr ::clients -1}}; init"
                ),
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
        profile = self.profile
        if profile:
            # Boot ROM may still be populating CHIPID after DAP reset.
            for attempt in range(40):
                chip = self.words(profile.chip_address)[0]
                if profile.matches(chip):
                    break
                if chip not in (0, 0xFFFFFFFF) or attempt == 39:
                    raise ValueError(
                        f"CHIPID {chip:#010x} does not match {profile.family}"
                    )
                time.sleep(0.025)
            found = dict(
                DEBUG_DEVICES[self.requested],
                chip_id=f"{chip:#010x}",
                revision="unverified",
                identification="family",
            )
            ids = [self.words(base + 0x1FE18)[0] for base in profile.bases]
            if not all(profile.matches_cpu(cpu) for cpu in ids):
                raise ValueError(
                    f"CPU signature mismatch for {profile.family}: {ids!r}"
                )
        else:
            chip = self.words(0xF0036140)[0]
            found = next(
                (d for d in DEVICES.values() if int(d["chip_id"], 0) == chip), None
            )
            if not found:
                raise ValueError(f"Unsupported CHIPID {chip:#010x}")
            ids = [self.words(base + 0x1FE18)[0] for base in BASES[:2]]
            if any(
                v & 0xFFFF00 != int(c["signature"], 0)
                for v, c in zip(ids, found["cores"])
            ):
                raise ValueError("CPU signature mismatch")
        if self.requested and found["name"] != self.requested:
            raise ValueError("Target mismatch: " + found["name"])
        if hasattr(self, "device") and self.device["chip_id"] != found["chip_id"]:
            raise ValueError("CHIPID changed. Restart aurix daemon.")
        self.device = found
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
        for target in reversed(self.targets):
            self.call(f"targets {target}; halt; wait_halt 3000")
        self.identify()

    def state_list(self):
        return " ".join(f"[string trim [{target} curstate]]" for target in self.targets)

    def snapshot(self):
        # Only for an existing session. No target selection, reset or memory read.
        states = self.call("list " + self.state_list()).split()
        if len(states) != len(self.targets):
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
        if self.call("list $::clients " + self.state_list()) != "0" + " halted" * len(
            self.targets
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
    core = args.get("core", 0)
    if core or op in ("evaluate", "peripheral"):
        validate_debug(op, args, t.device["name"])
    if not core:
        return debug_selected(t, op, args, core)
    # Session requests are serialized. Flash and subsequent clients expect CPU0.
    try:
        t.call(f"targets {t.targets[core]}")
        return debug_selected(t, op, args, core)
    finally:
        t.call(f"targets {t.targets[0]}")


def debug_selected(t, op, args, core):
    if op == "peripheral":
        name = args["register"]
        address, layout = peripherals(t.device["name"])[name]
        value = t.words(address)[0]
        fields = {key: (value >> shift) & ((1 << width) - 1)
                  for key, (shift, width) in layout.items()}
        return dict(register=name, address=hex(address), value=f"0x{value:08x}", fields=fields)
    if op == "regs":
        names = ["pc", "psw", "pcx", "lcx", "fcx", "icr"] + [
            f"{p}{n}" for p in "ad" for n in range(16)
        ]
        words = t.call("get_reg {" + " ".join(names) + "}").split()
        registers = dict(zip(words[::2], words[1::2]))
        if set(registers) != set(names):
            raise RuntimeError(f"Incomplete register read. Halt CPU{core} first.")
        return registers
    if op in ("info", "probe", "debug"):
        return dict(gdb=f"127.0.0.1:{GDB_PORT}", **t.identify())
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
        # IfxSmm_reg(def).h on TC4Dx, IfxScu_reg(def).h on TC2xx/TC3xx.
        if t.profile and t.profile.generation == "4":
            status = t.words(0xF0060104)[0]
            names = [
                "LVD",
                "PDCLDRST",
                "CLDPORST",
                "PORST",
                "SYSRST",
                "APPRST",
                "DBGRST",
                "TRRST",
            ]
            return {
                "RSTSTAT": hex(status),
                "flags": [v for i, v in enumerate(names) if status & 1 << i],
            }
        status = t.words(0xF0036050)[0]
        tc3 = t.profile and t.profile.generation == "3"
        bits = {
            0: "ESR0",
            1: "ESR1",
            3: "SMU",
            4: "SW",
            **{5 + i: f"STM{i}" for i in range(len(t.targets) if tc3 else 3)},
            16: "PORST",
            18: "CB0",
            19: "CB1",
            20: "CB3",
            23: "EVRC" if tc3 else "EVR13",
            24: "EVR33",
            25: "SWD",
            28: "STBYR",
        }
        if tc3:
            bits.update({26: "HSMS", 27: "HSMA", 29: "LBPORST", 30: "LBTERM"})
        return dict(
            RSTSTAT=hex(status), flags=[v for i, v in bits.items() if status & 1 << i]
        )
    if op == "trap":
        # TC4Dx reads the selected core's HRA bank.
        base = (t.profile.bases if t.profile else BASES)[core]
        dstr, pstr, addr = [t.words(base + x)[0] for x in (0x19010, 0x19200, 0x1901C)]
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
            return debug_selected(t, "read", dict(address=addr, length=size), core)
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
    if op in ("backtrace", "evaluate"):
        if t.call("set ::clients") != "0":
            raise RuntimeError("Disconnect external GDB first")
        options = [GDB, "-nx", "-batch", "-iex", "set auto-load off", Path(args["elf"]).resolve(strict=True)]
        if op == "evaluate":
            for setting in ("may-call-functions off", "may-write-memory off", "may-write-registers off",
                            "print elements 64", "print repeats 8"):
                options.extend(["-ex", "set " + setting])
            action = "print " + args["expression"]
        else:
            action = "bt"
        options.extend(["-ex", f"target remote 127.0.0.1:{GDB_PORT + core}"])
        result = command(options + ["-ex", action, "-ex", "disconnect"], timeout=20)
        if op == "backtrace":
            return dict(frames=result)
        match = re.search(r"(?ms)^\$\d+ = (.+)", result)
        if not match:
            raise ValueError(result or "Watch evaluation failed")
        return dict(expression=args["expression"], value=match[1].strip())
    cmd = {
        "halt": "halt",
        "run": "resume",
        "continue": "resume",
        "step": "step",
        "reset": "reset halt" if args.get("halt") else "reset run",
    }[op]
    return dict(
        command=cmd, output=t.call(cmd), state=t.call(f"{t.targets[core]} curstate")
    )

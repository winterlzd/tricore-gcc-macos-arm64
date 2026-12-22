"""AURIX debug and application PFlash profiles. UCB and DFlash are excluded."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DebugProfile:
    family: str
    bases: tuple[int, ...]
    tap_id: int | None = None

    @property
    def generation(self):
        return self.family[2]

    @property
    def targets(self):
        return [f"{self.family}.cpu{i}" for i in range(len(self.bases))]

    @property
    def cores(self):
        arch = {"2": "TC1.6", "3": "TC1.6.2P", "4": "TC1.8"}[self.generation]
        return [
            {"name": f"CPU{i}", "architecture": arch} for i in range(len(self.bases))
        ]

    @property
    def chip_address(self):
        return 0xAE400008 if self.generation == "4" else 0xF0036140

    @property
    def driver(self):
        return f"tc{self.generation}x_eflash"

    @property
    def burst(self):
        return 512 if self.generation == "4" else 256

    def check_capacity(self, chip, size):
        if not self.matches(chip):
            raise ValueError(f"Unexpected CHIPID for {self.family}")
        if self.generation == "4":
            # UCB_CHIPID.PROD identifies TC4Dx eFlash, not a size code.
            if size != 20 * 1024 * 1024:
                raise ValueError("Unknown TC4Dx application PFlash layout")
            return
        # SCU_CHIPID.FSIZE is usable storage, excluding address holes.
        kib = (
            256,
            512,
            1024,
            1536,
            2048,
            2560,
            3072,
            4096,
            5120,
            6144,
            7168,
            8192,
            10240,
            12288,
            14336,
            16384,
        )
        actual = kib[(chip >> 24) & 15] * 1024
        if actual != size:
            raise ValueError(
                f"PFlash size mismatch: CHIPID reports {actual}, layout requires {size}"
            )

    def matches(self, chip):
        # UCB_CHIPID.PROD on TC4Dx, SCU_CHIPID.CHTEC and CHID on TC2/3.
        # These fields identify a family, not a particular package or stepping.
        if self.generation == "4":
            return (chip >> 26) & 15 == 13
        technology = 0x40 if self.generation == "2" else 0x80
        return chip & 0xF0C0 == (int(self.family[3]) << 12) | technology

    def matches_cpu(self, cpu):
        # Same CPU_ID encodings as OpenOCD tricore_examine().
        code = cpu & 0xFFFFFF
        if self.generation == "2":
            return code & 0xFFFF00 == 0xB7C000 or code in (0xC0C011, 0xC0C012)
        if self.generation == "3":
            return code == 0xC0C021
        return code in (0xC0C031, 0xC0C032)

    def config(self, banks):
        # IFX DAP uses the configured TAP ID for OCMTS register selection.
        # Unknown TAP IDs use the TC2/3 register pair in OpenOCD aurix.c.
        ocmts = f"tc{self.generation}xx"
        tap = f"ifxdap newtap {self.family} ocmts -irlen 8"
        if self.tap_id is not None:
            tap += f" -expected-id {self.tap_id:#x}"
        commands = [
            "adapter driver miniwiggler",
            "transport select ifxdap",
            "reset_config srst_only",
            tap,
            f"ocmts create {ocmts} -chain-position {self.family}.ocmts",
        ]
        for i, name in enumerate(self.targets):
            commands.append(
                f"target create {name} tricore -coreid {i} -ocmts {ocmts} -dbgbase {self.bases[i]:#x}"
            )
        cpu = self.targets[0]
        commands.extend(
            [
                f"targets {cpu}",
                # GDB must not auto-probe (watchdog changes) or bypass the planner.
                "gdb memory_map disable",
                "gdb flash_program disable",
                f"{cpu} configure -work-area-phys 0x70000000 -work-area-size 0x8000 -work-area-backup 1",
            ]
        )
        # TC3x/4x use bank_number for the busy bit. No interleaved aliases.
        for bank in banks:
            base = int(bank["base"], 0) - 0x20000000
            commands.append(
                f"flash bank {bank['name']} {self.driver} {base:#x} {bank['size']:#x} 0 0 {cpu}"
            )
        return "; ".join(commands)


# OpenOCD be5be49 tcl/target/infineon and Infineon IfxCpu_reg.h.
# TC39x CPU5 skips slot 5. TC4Dx exposes six application CPUs, excluding CPUcs.
BASES = (0xF8800000, 0xF8820000, 0xF8840000, 0xF8860000, 0xF8880000, 0xF88C0000)
PROFILES = {
    "TC22x": DebugProfile("tc22x", BASES[:1]),
    "TC23x": DebugProfile("tc23x", BASES[:1]),
    "TC277": DebugProfile("tc27x", BASES[:3], 0x501DA083),
    "TC297": DebugProfile("tc29x", BASES[:3]),
    "TC364": DebugProfile("tc36x", BASES[:2], 0x10209083),
    "TC375": DebugProfile("tc37x", BASES[:3], 0x10207083),
    "TC387": DebugProfile("tc38x", BASES[:4], 0x20205083),
    "TC397": DebugProfile("tc39x", BASES, 0x20205083),
    "TC4Dx": DebugProfile(
        "tc4dx", tuple(0xF8800000 + i * 0x40000 for i in range(6)), 0x10225083
    ),
}

import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from aurix import core, flash
from aurix.service import Session

# Synthetic IDs except TC375 / TC27x examples in OpenOCD's driver and config.
CHIPS = {
    "TC22x": 0x02002040,
    "TC23x": 0x04003040,
    "TC277": 0x47467072,
    "TC297": 0x0B009040,
    "TC364": 0x07006080,
    "TC375": 0x89227580,
    "TC387": 0x0C008080,
    "TC397": 0x0F009080,
    "TC4Dx": 0x34000000,
}


class MemoryTarget:
    adapter = "miniwiggler-v3"
    proc = Mock(poll=lambda: None)
    bad_bank = None
    protected = False

    def __init__(self, name):
        self.device = dict(core.DEBUG_DEVICES[name], chip_id=hex(CHIPS[name]))
        self.sectors = {(s.bank, s.index): s for s in flash.geometry(self.device)}
        self.data = {}
        self.writes = []
        self.stopped = False

    def halt_all(self):
        self.stopped = True

    def check_stopped(self):
        assert self.stopped

    def words(self, addr, n):
        self.check_stopped()
        for start, data in self.data.items():
            if start <= addr < start + len(data):
                return struct.unpack_from(f"<{n}I", data, addr - start)
        raise RuntimeError("ECC")

    def call(self, command):
        self.check_stopped()
        _, op, num, *args = command.removeprefix("capture {").removesuffix("}").split()
        bank = int(num)
        layout = self.device["pflash"][bank]
        base = int(layout["base"], 0)
        if op == "probe":
            return ""
        if op == "info":
            state = (
                "not protected"
                if self.device["name"].startswith("TC3")
                else "protection state unknown"
            )
            if self.protected:
                state = "protected"
            rows = [
                f"#{bank} : {self.device['driver']} at {base - 0x20000000:#x}, size {layout['size']:#x}, buswidth 0, chipwidth 0"
            ]
            for i, size in enumerate(layout["logical"]):
                offset = self.sectors[bank, i].start - base
                rows.append(
                    f"\t#{i:3}: {offset:#010x} ({size:#x} {size // 1024}kB) {state}"
                )
            return "\n".join(rows[:-1] if bank == self.bad_bank else rows)
        if op == "erase_check":
            used = [
                f"#{i:3}: {s.start - base:#010x} ({s.size:#x} {s.size // 1024}kB) not erased"
                for (b, i), s in self.sectors.items()
                if b == bank and s.start in self.data
            ]
            return "successfully checked erase state\n" + (
                "\n".join(used) or "Bank is erased"
            )
        self.writes.append(command)
        if op == "erase_sector":
            assert args[0] == args[1]
            del self.data[self.sectors[bank, int(args[0])].start]
        elif op == "write_bank":
            data = Path(args[0]).read_bytes()
            pos = base + int(args[1], 0)
            burst = 512 if self.device["name"] == "TC4Dx" else 256
            assert pos % burst == len(data) % burst == 0
            sector = next(
                s for s in self.sectors.values() if s.start <= pos < s.start + s.size
            )
            off = pos - sector.start
            assert off + len(data) <= sector.size
            self.data.setdefault(sector.start, bytearray(sector.size))[
                off : off + len(data)
            ] = data
        else:
            raise AssertionError(command)


class FamilyFlashTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.file = self.root / "app.bin"
        self.file.write_bytes(b"hello")

    def test_all_drivers(self):
        self.assertEqual(CHIPS.keys(), core.PROFILES.keys())
        for name in CHIPS:
            with self.subTest(device=name):
                t = MemoryTarget(name)
                session = Session()
                session.target = t
                s = t.sectors[len(t.device["pflash"]) - 1, 1]
                args = {
                    "device": name,
                    "adapter": t.adapter,
                    "file": self.file,
                    "output": self.root,
                    "address": s.start - 0x20000000 + 17,
                }
                plan = session.execute("flash", dict(args, dry_run=True, live=True))
                self.assertEqual(plan["experimental"], name != "TC387")
                self.assertEqual(plan["driver"], t.device["driver"])
                self.assertEqual(plan["write_bytes"], 512 if name == "TC4Dx" else 256)
                self.assertEqual(t.writes, [])
                result = session.execute("flash", args)
                self.assertTrue(result["verified"])
                self.assertTrue(session.execute("verify", args)["verified"])
                self.assertEqual(
                    session.execute("capacity", args)["banks"][-1]["occupied"], [1]
                )
                self.assertTrue(
                    Path(
                        session.execute("backup", args)["backup"], "pflash.hex"
                    ).is_file()
                )
                t.data[s.start][0] = 32
                t.data[s.start][17] = 0
                result = session.execute("flash", args)
                self.assertEqual(
                    result["erase"], [f"{t.device['pflash'][-1]['name']}:S1"]
                )
                self.assertEqual(t.data[s.start][0], 32)
                self.assertTrue(
                    session.execute("erase", dict(args, bank=s.bank_name, sector=1))[
                        "verified"
                    ]
                )
                self.assertFalse(t.data)

    def test_cross_bank_checks_before_write(self):
        t = MemoryTarget("TC375")
        args = {"file": self.file, "address": 0x802FFFFE, "output": self.root}
        t.bad_bank = 1
        with self.assertRaisesRegex(RuntimeError, "Incomplete flash geometry"):
            flash.transaction(t, t.device, "flash", args)
        t.bad_bank = None
        t.protected = True
        with self.assertRaisesRegex(ValueError, "protected"):
            flash.transaction(t, t.device, "flash", args)
        t.protected = False
        t.device["chip_id"] = "0x87227580"
        with self.assertRaisesRegex(ValueError, "size mismatch"):
            flash.transaction(t, t.device, "flash", args)
        self.assertEqual(t.writes, [])
        t.device["chip_id"] = hex(CHIPS["TC375"])
        result = flash.transaction(t, t.device, "flash", args)
        self.assertEqual(result["touched"], ["PF0:S191", "PF1:S0"])
        self.assertEqual(result["write_bytes"], 512)

    def test_invalid_before_attach(self):
        with patch("aurix.service.Target") as target:
            for name, addr in [
                ("TC364", 0x801FFFFE),
                ("TC375", 0xAF400000),
                ("TC4Dx", 0xAE400000),
                ("TC4Dx", 0x84000000),
                ("TC277", 0x80000000),
            ]:
                with self.subTest(name=name, addr=addr), self.assertRaises(ValueError):
                    Session().execute(
                        "flash", {"device": name, "address": addr, "file": self.file}
                    )
            target.assert_not_called()

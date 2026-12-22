import io
import json
import os
import plistlib
import struct
import subprocess
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock, call, patch

from aurix import cli, core, daemon, flash, mcp
from aurix.core import DEVICES, ROOT
from aurix.image import BASE, END, read_image
from aurix.service import Session
from aurix.terminal import Terminal

DEVICE = DEVICES["TC264DA"]
PF1 = 0xA0100000


class AdapterTests(unittest.TestCase):
    def probe_name(self, root):
        with (
            patch.object(core, "command", return_value="bus 0 address 4 058b:0043 USB"),
            patch.object(core.shutil, "which", return_value="/usr/sbin/ioreg"),
            patch.object(
                core.subprocess, "check_output", return_value=plistlib.dumps(root)
            ),
        ):
            return core.adapters()[0]["name"]

    def test_ioreg_root_formats(self):
        probe = {"idVendor": 0x058B, "idProduct": 0x43, "USB Product Name": "DAS"}
        hub = {"IORegistryEntryChildren": [probe]}
        for root in (hub, [hub], probe):
            with self.subTest(root=root):
                self.assertEqual(self.probe_name(root), "DAS")

    def test_unexpected_ioreg_nodes_keep_usb_name(self):
        invalid_name = {"idVendor": 0x058B, "idProduct": 0x43, "USB Product Name": 1}
        for root in ("unknown", [42], {"IORegistryEntryChildren": 1}, {}, invalid_name):
            with self.subTest(root=root):
                self.assertEqual(self.probe_name(root), "USB")


class FakeTarget:
    device = DEVICE
    gap = None

    def __init__(self, old=None):
        self.data = old
        self.writes = []

    def halt_all(self):
        pass

    def check_stopped(self):
        pass

    def words(self, addr, n):
        if self.gap is not None and addr <= self.gap < addr + n * 4:
            raise RuntimeError("ECC")
        return struct.unpack_from(f"<{n}I", self.data, addr - PF1)

    def call(self, cmd):
        if cmd == "flash probe 1":
            return ""
        if cmd == "capture {flash erase_check 1}":
            return "successfully checked erase state\n\t" + (
                "Bank is erased"
                if self.data is None
                else "#  0: 0x00000000 (0x4000 16kB) not erased"
            )
        self.writes.append(cmd)
        if cmd == "flash erase_sector 1 0 0":
            self.data = None
        elif cmd.startswith("flash write_bank 1 "):
            _, _, _, path, offset = cmd.split()
            data = Path(path).read_bytes()
            pos = int(offset, 0)
            assert pos % 256 == len(data) % 256 == 0
            if self.data is None:
                self.data = bytearray(16384)
            self.data[pos : pos + len(data)] = data
        else:
            raise AssertionError(cmd)


class Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.file = self.folder / "test.bin"
        self.file.write_bytes(b"HELLO")
        self.args = dict(file=self.file, address=PF1 + 31, output=self.folder)

    def test_geometry(self):
        sectors = list(flash.geometry(DEVICE))
        self.assertEqual(len(sectors), 48)
        self.assertEqual(sectors[23].start, PF1)
        self.assertEqual(sectors[-1].start + sectors[-1].size, END)
        for bank in DEVICE["pflash"]:
            self.assertEqual(sum(bank["physical"]), sum(bank["logical"]))

    def test_address_and_crc(self):
        for addr in [None, 0x70000000, 0xAF100000, END - 4]:
            with self.assertRaises(ValueError):
                read_image(self.file, addr)
        self.assertIn(PF1, read_image(self.file, 0x80100000))
        self.file.write_bytes(bytes(32))
        with self.assertRaisesRegex(ValueError, "CRC"):
            flash.transaction(None, DEVICE, "flash", dict(self.args, address=BASE))

    def test_srecord(self):
        path = self.file.with_suffix(".s19")
        path.write_text("S306A01000001237\nS70500000000FA\n")
        self.assertEqual(read_image(path)[PF1][0][0], 18)
        path.write_text("S306A01000001236\nS70500000000FA\n")
        self.assertRaises(ValueError, read_image, path)

    def test_hex_validation(self):
        path = self.file.with_suffix(".hex")
        line = ":02000004A0104A\n:0100000012ED\n"
        for content in [line, line + line + ":00000001FF", line + ":00000001FE"]:
            path.write_text(content)
            self.assertRaises(ValueError, read_image, path)

    def test_blank_and_skip(self):
        target = FakeTarget()
        plan = flash.transaction(target, DEVICE, "flash", dict(self.args, dry_run=True))
        self.assertFalse(target.writes)
        self.assertEqual(plan["write_pages"], [["0xa0100000", "0xa0100100"]])
        result = flash.transaction(target, DEVICE, "flash", self.args)
        self.assertEqual(result["erase"], [])
        self.assertEqual(target.data[31:36], b"HELLO")
        target.writes.clear()
        flash.transaction(target, DEVICE, "flash", self.args)
        self.assertFalse(target.writes)

    def test_preserve_and_backup(self):
        target = FakeTarget(bytearray(b"X" * 16384))
        result = flash.transaction(target, DEVICE, "flash", self.args)
        self.assertEqual(result["erase"], ["PF1:S0"])
        self.assertEqual(target.data, b"X" * 31 + b"HELLO" + b"X" * (16384 - 36))
        original = read_image(Path(result["backup"]) / "pflash.hex")
        self.assertEqual(original[PF1][0], b"X" * 32)
        flash.transaction(
            target, DEVICE, "erase", dict(self.args, bank="PF1", sector=0)
        )
        self.assertIsNone(target.data)

    def test_flash_batched_readback(self):
        target = FakeTarget()
        self.file.write_bytes(b"X" * 16384)
        with patch.object(target, "words", wraps=target.words) as words:
            flash.transaction(target, DEVICE, "flash", dict(self.args, address=PF1))
        reads = [call(PF1 + offset, 256) for offset in range(0, 16384, 1024)]
        self.assertEqual(words.call_args_list, reads * 2)

    @patch.dict(os.environ, COLUMNS="80")
    def test_flash_progress_counts_only_verified_chunks(self):
        events = []
        target = FakeTarget()
        result = flash.transaction(target, DEVICE, "flash", self.args, events.append)
        self.assertEqual(result["capacity_bytes"], END - BASE)
        self.assertEqual(result["write_bytes"], 256)
        self.assertEqual(result["image_bytes"], 5)
        for phase, total in [
            ("scan", 16384),
            ("rescan", 16384),
            ("write", 256),
            ("verify", 64),
        ]:
            samples = [e for e in events if e["phase"] == phase]
            self.assertEqual(samples[0]["done"], 0)
            self.assertEqual(samples[-1]["done"], total)
            self.assertEqual(samples[-1]["total"], total)
        output = io.StringIO()
        renderer = Terminal("tui", output)
        for event in events:
            renderer(event)
        renderer.finish()
        self.assertIn("PFlash 2.5 MiB", output.getvalue())
        self.assertIn("\rWrite     100%", output.getvalue())
        self.assertIn("\rVerify    100%", output.getvalue())
        self.assertIn("/s", output.getvalue())
        output = io.StringIO()
        plain = Terminal("plain", output)
        for event in events:
            plain(event)
        self.assertNotIn("\r", output.getvalue())
        events.clear()
        flash.transaction(target, DEVICE, "flash", self.args, events.append)
        self.assertNotIn("write", [e["phase"] for e in events])

    def test_failed_readback_never_reports_write_complete(self):
        events = []
        target = FakeTarget()
        target.gap = PF1 + 32
        with self.assertRaisesRegex(RuntimeError, "ECC"):
            flash.transaction(target, DEVICE, "flash", self.args, events.append)
        self.assertEqual(events[-1]["phase"], "write")
        self.assertEqual(events[-1]["done"], 0)

    def test_capacity_uses_logical_sector_geometry(self):
        target = FakeTarget()
        with patch.object(flash, "nonblank", side_effect=[{0, 8}, {24}]):
            banks = flash.capacity(target)["banks"]
        self.assertEqual([b["occupied_bytes"] for b in banks], [49152, 262144])
        self.assertFalse(target.writes)

    def test_events_and_status(self):
        result = subprocess.check_output(
            [
                ROOT / "bin/aurix",
                "--events",
                "flash",
                self.file,
                "--dry-run",
                "--address",
                "0xA0100000",
            ]
        )
        data = json.loads(result)["result"]
        self.assertEqual(data["mode"], "offline")
        self.assertEqual(data["capacity_bytes"], END - BASE)
        with (
            patch("aurix.cli.daemon.manage", return_value={"running": False}) as manage,
            patch("aurix.cli.daemon.execute") as execute,
        ):
            data = cli.dispatch("status", {"device": "TC264D"}, self.fail)
        manage.assert_called_once()
        self.assertEqual(manage.call_args.args[0], "status")
        execute.assert_not_called()
        self.assertEqual(data["device"], "TC264D")

    def test_daemon_event_stream_and_read_only_monitor(self):
        target = FakeTarget()
        target.proc = Mock()
        target.proc.poll.return_value = None
        target.adapter = "miniwiggler-v3"
        target.snapshot = Mock(return_value={"states": ["running", "halted"]})
        token = self.folder / "token"
        token.write_text("test-token")
        with ThreadingHTTPServer(("127.0.0.1", 0), daemon.Handler) as server:
            server.auth = b"Bearer test-token"
            server.session = Session()
            server.session.target = target
            server.stopping = False
            server.lock = threading.Lock()
            thread = threading.Thread(
                target=server.serve_forever, kwargs={"poll_interval": 0.01}
            )
            thread.start()
            try:
                with (
                    patch.object(daemon, "PORT", server.server_port),
                    patch.object(daemon, "TOKEN", token),
                ):
                    with server.lock:
                        self.assertTrue(daemon.manage("status", monitor=True)["busy"])
                    target.snapshot.assert_not_called()
                    status = daemon.manage("status", monitor=True)
                    self.assertEqual(status["target"]["states"], ["running", "halted"])
                    self.assertFalse(target.writes)
                    args = [
                        "aurix",
                        "flash",
                        str(self.file),
                        "--address",
                        hex(PF1 + 31),
                        "--output",
                        str(self.folder),
                        "--events",
                    ]
                    output = io.StringIO()
                    with redirect_stdout(output), patch("sys.argv", args):
                        cli.main()
                    events = [
                        json.loads(line) for line in output.getvalue().splitlines()
                    ]
                    self.assertTrue(events[-1]["result"]["verified"])
                    self.assertEqual(events[-2]["progress"]["phase"], "verify")
                    self.assertEqual(events[-2]["progress"]["done"], 64)
                    self.assertEqual(target.data[31:36], b"HELLO")
            finally:
                server.shutdown()
                thread.join()

    def test_verify_sparse_mask_and_failure(self):
        target = FakeTarget(bytearray(b"X" * 16384))
        target.gap = PF1 + 1056
        pages = {PF1 + i: (b"X" * 32, b"\1" * 32) for i in range(0, 1056, 32)}
        pages[PF1 + 1088] = (b"X" + bytes(31), b"\1" + bytes(31))
        with patch.object(target, "words", wraps=target.words) as words:
            flash.verify(target, pages)
        self.assertEqual(
            words.call_args_list,
            [call(PF1, 256), call(PF1 + 1024, 8), call(PF1 + 1088, 8)],
        )
        target.data[1023] = 0
        with self.assertRaisesRegex(
            ValueError, f"Verify failed at page {PF1 + 992:#x}"
        ):
            flash.verify(target, pages)
        target.gap = PF1 + 32
        with self.assertRaisesRegex(RuntimeError, "ECC"):
            flash.verify(target, pages)

    def test_gap_blocks_erase(self):
        target = FakeTarget(bytearray(16384))
        target.gap = PF1 + 256
        with self.assertRaisesRegex(RuntimeError, "partial backup"):
            flash.transaction(target, DEVICE, "flash", self.args)
        self.assertFalse(target.writes)
        self.assertTrue(list(self.folder.glob("*/partial.hex")))

    def test_mcp_guards(self):
        self.assertEqual(len(mcp.TOOLS), 17)
        for args in [{}, {"confirm": False}, {"confirm": "true"}]:
            self.assertRaises(ValueError, mcp.invoke, "flash_program", args, self.fail)
        self.assertTrue(mcp.invoke("flash_plan", {}, lambda op, args: args["dry_run"]))

    def test_json_cli(self):
        for addr in ("0x80100000", "invalid"):
            result = subprocess.run(
                [
                    ROOT / "bin/aurix",
                    "flash",
                    self.file,
                    "--dry-run",
                    "--json",
                    "--address",
                    addr,
                ],
                capture_output=True,
            )
            data = json.loads(result.stdout)
            if addr == "invalid":
                self.assertIn("error", data)
                self.assertNotEqual(result.returncode, 0)
            else:
                self.assertEqual(data["touched"], ["PF1:S0"])

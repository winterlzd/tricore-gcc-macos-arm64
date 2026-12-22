import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aurix import core, daemon
from aurix.service import Session, prepare


class ProjectTargets(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    @patch("aurix.core.packages.prepare")
    def test_template_selection(self, prepare_packages):
        self.assertEqual(
            {board["device"] for board in core.BOARDS.values()}, set(core.MAPS)
        )
        for name, board in core.BOARDS.items():
            with self.subTest(board=name):
                folder = self.root / name
                core.new(folder, name, board_library=False)
                self.assertEqual(core.load(folder / "aurix.json")["board"], name)
                self.assertTrue((folder / "main.c").is_file())
                self.assertEqual(
                    prepare("status", {}, folder)["device"], board["device"]
                )
                if board["device"] in core.DEVICES:
                    self.assertTrue((folder / ".vscode/launch.json").is_file())
                else:
                    self.assertFalse((folder / ".vscode/launch.json").exists())
                    flags = (folder / "target.cmake").read_text()
                    self.assertIn(board["cpu"], flags)
                    self.assertIn(board["device"], flags)
                    self.assertEqual(
                        (folder / "cpu0.ld").exists(), board["cpu"] == "tc162"
                    )

    def test_offline_project_blocks_attach_even_with_override(self):
        (self.root / "aurix.json").write_text('{"board":"tc375"}')
        with (
            patch("aurix.daemon.manage") as manage,
            patch("aurix.daemon.Path.cwd", return_value=self.root),
        ):
            for op in (
                "probe",
                "debug",
                "flash",
                "capacity",
                "backup",
                "verify",
                "erase",
                "reset",
            ):
                with self.subTest(op=op), self.assertRaisesRegex(ValueError, "offline"):
                    daemon.execute(op, {"device": "TC264DA"})
            with self.assertRaisesRegex(ValueError, "offline"):
                daemon.execute("flash", {"live": True, "dry_run": True})
            manage.assert_not_called()

    def test_reference_coverage_without_programming_assumptions(self):
        file = self.root / "test.bin"
        file.write_bytes(bytes(64))
        for device, address, sectors in [
            ("TC375", 0x802FFFE0, ["PF0:S191", "PF1:S0"]),
            ("TC364", 0x804FFFC0, ["PF1:S127"]),
            ("TC4Dx", 0xA0200000, ["P01:S0"]),
            ("TC22x", 0x80000000, ["PF0:S0"]),
        ]:
            args = {
                "file": str(file),
                "dry_run": True,
                "device": device,
                "address": address,
            }
            result = Session().execute("flash", args)
            self.assertEqual(result["touched"], sectors)
            self.assertEqual(result["image_bytes"], 64)
            self.assertTrue(result["reference_only"])
            self.assertNotIn("possible_erase", result)
        with self.assertRaisesRegex(ValueError, "Outside"):
            Session().execute("flash", {**args, "address": 0xA00FFFF0})
        for address in (0x801FFFE0, 0xA0200000, 0x802FFFE0, 0xA0500000):
            with (
                self.subTest(address=address),
                self.assertRaisesRegex(ValueError, "Outside"),
            ):
                Session().execute(
                    "flash", {**args, "device": "TC364", "address": address}
                )

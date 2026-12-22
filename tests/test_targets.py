import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from aurix import core, daemon
from aurix.debug import Target, debug
from aurix.profiles import PROFILES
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
                launch = core.load(folder / ".vscode/launch.json")["configurations"][0]
                self.assertEqual(launch["miDebuggerServerAddress"], "127.0.0.1:3333")
                if board["device"] not in core.DEVICES:
                    flags = (folder / "target.cmake").read_text()
                    self.assertIn(board["cpu"], flags)
                    self.assertIn(board["device"], flags)
                    self.assertEqual(
                        (folder / "cpu0.ld").exists(), board["cpu"] == "tc162"
                    )

    def test_project_rejects_device_override(self):
        (self.root / "aurix.json").write_text('{"board":"tc375"}')
        self.assertEqual(prepare("debug", {}, self.root)["device"], "TC375")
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
                with (
                    self.subTest(op=op),
                    self.assertRaisesRegex(ValueError, "mismatch"),
                ):
                    daemon.execute(op, {"device": "TC264DA"})
            manage.assert_not_called()

    def test_guards_before_attach_and_on_reuse(self):
        with patch("aurix.service.Target") as target:
            session = Session()
            args = prepare("debug", {"device": "TC375"}, self.root)
            for op in ("flash", "verify"):
                with self.subTest(op=op), self.assertRaises(ValueError):
                    session.execute(op, args)
            with self.assertRaisesRegex(ValueError, "protected"):
                session.execute("erase", dict(args, bank="PF0", sector=0))
            target.assert_not_called()
            t = target.return_value
            t.device = core.DEBUG_DEVICES["TC375"]
            t.adapter = args["adapter"]
            t.proc.poll.return_value = None
            t.identify.return_value = {"name": "TC375"}
            self.assertEqual(session.execute("debug", args)["name"], "TC375")
            target.assert_called_once_with("miniwiggler-v3", "TC375")
            with self.assertRaisesRegex(ValueError, "mismatch"):
                session.execute("halt", dict(args, device="TC397"))
            with self.assertRaisesRegex(ValueError, "PFlash"):
                session.execute("capacity", dict(args, device=None))
            t.call.assert_not_called()

    def test_debug_profiles(self):
        # Synthetic CHIPIDs exercise product fields, not measured stepping IDs.
        cases = {
            "TC22x": (0x2040, 1, 0xF881FE18),
            "TC23x": (0x3040, 1, 0xF881FE18),
            "TC277": (0x47467072, 3, 0xF885FE18),
            "TC297": (0x9040, 3, 0xF885FE18),
            "TC364": (0x6080, 2, 0xF883FE18),
            "TC375": (0x7080, 3, 0xF885FE18),
            "TC387": (0x8080, 4, 0xF887FE18),
            "TC397": (0x9080, 6, 0xF88DFE18),
            "TC4Dx": (0x34000000, 6, 0xF895FE18),
        }
        self.assertEqual(set(cases), set(PROFILES))
        self.assertEqual(set(core.DEBUG_DEVICES), set(core.MAPS))
        for name, (chip, count, last) in cases.items():
            with self.subTest(device=name):
                t = Target.__new__(Target)
                t.requested = name
                t.profile = PROFILES[name]
                t.targets = t.profile.targets
                t.adapter = "miniwiggler-v3"
                t.product = "JDS"
                cpu = {"2": 0xB7C002, "3": 0xC0C021, "4": 0xC0C031}[name[2]]
                t.words = Mock(side_effect=[[chip]] + [[cpu]] * count)
                data = t.identify()
                self.assertEqual(data["identification"], "family")
                self.assertEqual(data["experimental"], name != "TC387")
                self.assertEqual(len(data["cores"]), count)
                self.assertEqual(
                    t.words.call_args_list[0].args[0],
                    0xAE400008 if name == "TC4Dx" else 0xF0036140,
                )
                t.words.assert_called_with(last)
                t.call = Mock(return_value="halted " * count)
                self.assertEqual(t.snapshot()["states"], ["halted"] * count)
                self.assertIn(t.targets[-1], t.call.call_args.args[0])
                t.call.side_effect = ["", "halted"]
                self.assertEqual(debug(t, "halt", {})["state"], "halted")
                t.call.assert_called_with(f"{t.targets[0]} curstate")
                t.words.side_effect = [[0x05476852]]
                with self.assertRaisesRegex(ValueError, "CHIPID"):
                    t.identify()
                t.words.side_effect = [[chip]] + [[cpu]] * (count - 1) + [[0]]
                with self.assertRaisesRegex(ValueError, "CPU signature"):
                    t.identify()

    def test_reset_decoding(self):
        for name, addr, value, flags in [
            ("TC277", 0xF0036050, 1 << 23, ["EVR13"]),
            ("TC364", 0xF0036050, (1 << 23) | (1 << 7), ["EVRC"]),
            ("TC397", 0xF0036050, 1 << 10, ["STM5"]),
            ("TC4Dx", 0xF0060104, 0x48, ["PORST", "DBGRST"]),
        ]:
            with self.subTest(device=name):
                t = Target.__new__(Target)
                t.profile = PROFILES[name]
                t.targets = t.profile.targets
                t.words = Mock(return_value=[value])
                self.assertEqual(debug(t, "reset-reason", {})["flags"], flags)
                t.words.assert_called_once_with(addr)

    @unittest.skipUnless(core.OCD.exists(), "direct OpenOCD not installed")
    def test_openocd_config_without_usb(self):
        for name, profile in PROFILES.items():
            with self.subTest(device=name):
                banks = core.MAPS[name]["pflash"]
                config = profile.config(banks)
                result = core.command(
                    [
                        core.OCD,
                        "-c",
                        config,
                        "-c",
                        "echo [join [target names] ,]",
                        "-c",
                        "flash banks",
                        "-c",
                        "shutdown",
                    ]
                )
                self.assertIn(",".join(profile.targets), result)
                self.assertEqual(result.count("buswidth"), len(banks))
                for index, bank in enumerate(banks):
                    base = int(bank["base"], 0) - 0x20000000
                    self.assertIn(
                        f"#{index} : {bank['name']} ({profile.driver}) at {base:#010x}, size {bank['size']:#010x}",
                        result,
                    )

    def test_reference_coverage_without_programming_assumptions(self):
        file = self.root / "test.bin"
        file.write_bytes(bytes(64))
        for device, address, sectors in [
            ("TC375", 0x802FFFE0, ["PF0:S191", "PF1:S0"]),
            ("TC387", 0x80900000, ["PF3:S0"]),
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
            self.assertEqual(result["experimental"], device != "TC387")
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

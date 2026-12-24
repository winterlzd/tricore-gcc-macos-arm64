import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

from aurix import core
from aurix.cli import parser
from aurix.debug import debug, disassemble, peripherals
from aurix.service import Session


class Examples(unittest.TestCase):
    @patch("aurix.core.packages.prepare")
    def test_all_boards(self, prepare):
        with tempfile.TemporaryDirectory() as root:
            for key, board in core.BOARDS.items():
                for name in core.EXAMPLES:
                    project = Path(root) / key / name
                    with self.subTest(board=key, example=name):
                        if name == "multicore" and board["device"] in ("TC22x", "TC23x"):
                            prepare.reset_mock()
                            with self.assertRaisesRegex(ValueError, "Unsupported example"):
                                core.new(project, key, example=name)
                            prepare.assert_not_called()
                            self.assertFalse(project.exists())
                            continue
                        result = core.new(project, key, example=name)
                        self.assertEqual(result["example"], name)
                        self.assertEqual(core.load(project / "aurix.json")["example"], name)
                        self.assertIn("set(EXAMPLE " + name + ")", (project / "target.cmake").read_text())
                        header = (project / "board.h").read_text()
                        self.assertNotIn("${", header)
                        if key == "longqiu-tc387":
                            self.assertIn("LED_PIN 5", header)
                            self.assertIn("MODULE_ASCLIN0", header)
                            self.assertIsNone(result["library"])
                        if key == "seekfree-tc264":
                            self.assertIn("LED_PIN 9", header)
                            self.assertIn("MODULE_ASCLIN2", header)
                        for file in ("flash.ld", "startup.c", "start.S", "main.c", "CMakeLists.txt"):
                            self.assertTrue((project / file).is_file())

    def test_parser(self):
        for key, example in (("seekfree-tc264", "blink"), ("longqiu-tc387", "uart")):
            args = parser().parse_args(["new", example, "--board", key, "--example", example])
            self.assertEqual((args.board, args.example), (key, example))


class CoreDebug(unittest.TestCase):
    def setUp(self):
        self.target = Mock(device={"name": "TC387"}, targets=[f"tc38x.cpu{i}" for i in range(4)])

    @patch("aurix.service.Target")
    def test_reject_before_reset(self, target):
        for op, args in (
            ("halt", {"core": -1}), ("step", {"core": 1}),
            ("evaluate", {"expression": "x\nshell echo test"}),
            ("evaluate", {"expression": "i = 42"}),
            ("evaluate", {"expression": "i++"}),
            ("evaluate", {"expression": "i >>= 1"}),
            ("peripheral", {"register": "ASCLIN2_BITCON"}),
        ):
            with self.subTest(op=op, args=args), self.assertRaises(ValueError):
                Session().execute(op, dict(device="TC22x", adapter="miniwiggler-v3", **args))
        target.assert_not_called()

    def test_restore_cpu0(self):
        self.target.call.side_effect = ["", "", "halted", ""]
        self.assertEqual(debug(self.target, "halt", {"core": 2})["state"], "halted")
        self.assertEqual(self.target.call.call_args_list, [
            call("targets tc38x.cpu2"), call("halt"), call("tc38x.cpu2 curstate"), call("targets tc38x.cpu0")
        ])
        self.target.call.side_effect = ["", RuntimeError("failed"), ""]
        with self.assertRaises(RuntimeError):
            debug(self.target, "step", {"core": 1})
        self.target.call.assert_called_with("targets tc38x.cpu0")

    @patch("aurix.debug.command", return_value="main () at main.c:3\n$1 = 3.5")
    def test_watch_uses_selected_gdb(self, command):
        self.target.call.side_effect = ["", "0", ""]
        result = debug(self.target, "evaluate", {"core": 3, "elf": __file__, "expression": "gain + 2"})
        self.assertEqual(result["value"], "3.5")
        arguments = command.call_args.args[0]
        self.assertIn("target remote 127.0.0.1:3336", arguments)
        self.assertIn("set may-write-memory off", arguments)
        self.assertIn("set may-call-functions off", arguments)
        self.assertLess(arguments.index("set may-write-memory off"), arguments.index("target remote 127.0.0.1:3336"))
        self.assertIn("print gain + 2", arguments)

    def test_peripherals(self):
        self.target.words.return_value = [0x40010200]
        result = debug(self.target, "peripheral", {"register": "ASCLIN0_FRAMECON"})
        self.target.words.assert_called_once_with(0xF0000618)
        self.assertEqual(result["fields"]["PEN"], 1)
        self.assertEqual(result["fields"]["STOP"], 1)
        self.assertEqual(peripherals("TC4Dx")["ASCLIN0_FRAMECON"][0], 0xF46C0110)
        self.assertEqual(peripherals("TC264DA")["P20_OUT"][0], 0xF003C000)

    @patch("aurix.debug.command", return_value="file\n\n80001000: 00 00 nop")
    def test_offline_disassembly(self, command):
        self.assertIn("nop", disassemble(__file__, "0x80001000")["output"])
        self.assertIn("--stop-address=0x80001100", command.call_args.args[0])

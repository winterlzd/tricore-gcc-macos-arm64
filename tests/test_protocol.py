import http.client
import json
import subprocess
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock, patch

from aurix import daemon
from aurix.core import DEVICES, MAPS, ROOT
from aurix.debug import Target, debug
from aurix.service import Session


class ProtocolTests(unittest.TestCase):
    def test_remove_debug_points(self):
        target = Mock()
        with patch("aurix.debug.symbol", return_value=(0x70000020, 4)):
            for op, expected in [("unbreak", "rbp"), ("unwatch", "rwp")]:
                debug(target, op, {"elf": "test.elf", "symbol": "flag"})
                target.call.assert_called_with(f"{expected} 0x70000020")

    def test_http(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), daemon.Handler) as server:
            server.auth = b"Bearer test"
            server.session = Session()
            server.stopping = False
            server.lock = threading.Lock()
            worker = threading.Thread(
                target=server.serve_forever, kwargs={"poll_interval": 0.01}
            )
            worker.start()

            def post(method, params=None, token="test"):
                conn = http.client.HTTPConnection(*server.server_address, timeout=5)
                try:
                    conn.request(
                        "POST",
                        "/mcp",
                        json.dumps(
                            dict(
                                jsonrpc="2.0", method=method, id=1, params=params or {}
                            )
                        ),
                        {"Authorization": "Bearer " + token},
                    )
                    res = conn.getresponse()
                    if res.status != 200:
                        return res.status
                    return json.load(res)["result"]
                finally:
                    conn.close()

            try:
                self.assertEqual(post("initialize", token="wrong"), 403)
                self.assertIn("tools", post("initialize")["capabilities"])
                self.assertEqual(len(post("tools/list")["tools"]), 17)
                with tempfile.TemporaryDirectory() as d:
                    path = Path(d) / "demo.bin"
                    path.write_bytes(bytes(256))
                    result = post(
                        "tools/call",
                        dict(
                            name="flash_plan",
                            arguments=dict(file=str(path), address=0xA0100000),
                        ),
                    )
                    self.assertEqual(result["structuredContent"]["touched"], ["PF1:S0"])
                    self.assertIsNone(server.session.target)
            finally:
                server.shutdown()
                worker.join()

    def test_stdio(self):
        lines = [
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "method": "tools/list", "id": 2},
        ]
        text = subprocess.check_output(
            [ROOT / "bin/aurix", "mcp"],
            text=True,
            input="\n".join(map(json.dumps, lines)),
        )
        self.assertEqual(len(json.loads(text)["result"]["tools"]), 17)

    def test_chip_guard(self):
        t = Target.__new__(Target)
        t.adapter = "seekfree"
        t.product = "JDS"
        values = {
            0xF0036140: 0x05476852,
            0xF881FE18: 0x00B7C002,
            0xF883FE18: 0x00C0C012,
        }
        t.words = lambda addr: [values[addr]]
        self.assertEqual(t.identify()["name"], "TC264DA")
        values[0xF883FE18] = 0
        self.assertRaises(ValueError, t.identify)
        values[0xF0036140] = 0x201E8083
        self.assertRaises(ValueError, t.identify)

    def test_map_boundaries(self):
        self.assertEqual(set(DEVICES), {"TC264D", "TC264DA"})
        for model, d in MAPS.items():
            for b in d["pflash"]:
                self.assertEqual(sum(b["logical"]), b["size"], model)
                self.assertEqual(sum(b["physical"]), b["size"], model)
                self.assertEqual(len(b["logical"]), b["sectors"], model)

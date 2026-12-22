import os
import signal
import subprocess
import sys
import unittest
from unittest.mock import patch

from aurix import cli, daemon, ports


class OwnershipTests(unittest.TestCase):
    def setUp(self):
        self.service = ports.Listener(101, 1, os.getuid(), "Python")
        self.sockets = {daemon.PORT: self.service}
        self.state = {"running": True, "pid": 101, "busy": False}
        for mock in (
            patch.object(ports, "listeners", return_value=self.sockets),
            patch.object(
                ports, "process", return_value=("start", "/bin/aurix daemon serve")
            ),
            patch.object(
                daemon, "manage", side_effect=lambda *a, **kw: self.state.copy()
            ),
        ):
            mock.start()
            self.addCleanup(mock.stop)
        kill = patch.object(os, "kill")
        self.kill = kill.start()
        self.addCleanup(kill.stop)

    def test_own_openocd_and_per_core_ports(self):
        for port in range(3333, 3336):
            self.sockets[port] = ports.Listener(102, 101, os.getuid(), "openocd")
        self.assertNotIn("blocker", ports.status("TC387"))
        self.sockets[3336] = ports.Listener(103, 1, os.getuid(), "openocd")
        self.assertNotIn("blocker", ports.status("TC375"))
        blocker = ports.status("TC387")["blocker"]
        self.assertEqual((blocker["pid"], blocker["port"]), (103, 3336))
        self.assertRaises(RuntimeError, ports.preempt, "TC375", blocker["id"])
        self.kill.assert_not_called()

    def test_busy_daemon_must_still_be_running_same_job(self):
        self.state.update(busy=True, activity="first")
        blocker = ports.status("TC387")["blocker"]
        self.assertEqual(blocker["pid"], self.service.pid)
        self.state.update(activity="second")
        self.assertRaises(RuntimeError, ports.preempt, "TC387", blocker["id"])
        self.state.update(busy=False, activity=None)
        self.assertRaises(RuntimeError, ports.preempt, "TC387", blocker["id"])
        self.kill.assert_not_called()

    def test_stale_and_protected_listener(self):
        self.sockets[3333] = ports.Listener(104, 1, os.getuid(), "other")
        original = ports.status("TC387")["blocker"]["id"]
        with patch.object(
            ports, "process", return_value=("later", "/bin/aurix daemon serve")
        ):
            self.assertRaises(RuntimeError, ports.preempt, "TC387", original)
        for pid, uid in (
            (1, os.getuid()),
            (os.getppid(), os.getuid()),
            (109, os.getuid() + 1),
        ):
            self.sockets[3333] = ports.Listener(pid, 1, uid, "other")
            self.assertRaises(RuntimeError, ports.preempt, "TC387", original)
            current = ports.status("TC387")["blocker"]["id"]
            self.assertRaises(RuntimeError, ports.preempt, "TC387", current)
        self.kill.assert_not_called()

    def test_busy_daemon_releases_port(self):
        self.state.update(busy=True)
        blocker = ports.status("TC387")["blocker"]
        self.kill.side_effect = lambda *_: self.sockets.clear()
        result = ports.preempt("TC387", blocker["id"])
        self.assertEqual(result["pid"], self.service.pid)
        self.kill.assert_called_once_with(self.service.pid, signal.SIGTERM)


@unittest.skipUnless(sys.platform == "darwin", "macOS lsof and ps")
class LocalListenerTests(unittest.TestCase):
    def test_preempt_only_test_child(self):
        script = """
import signal, socket, sys, time
if sys.argv[1] == 'ignore':
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
s = socket.socket()
s.bind(('127.0.0.1', 0))
s.listen()
print(s.getsockname()[1], flush=True)
time.sleep(15)
"""
        for mode, expected in (("exit", signal.SIGTERM), ("ignore", signal.SIGKILL)):
            with (
                self.subTest(mode=mode),
                subprocess.Popen(
                    [sys.executable, "-c", script, mode], stdout=subprocess.PIPE
                ) as child,
            ):
                try:
                    port = int(child.stdout.readline())
                    with (
                        patch.object(daemon, "PORT", port),
                        patch.object(daemon, "manage") as manage,
                    ):
                        blocker = ports.status("TC387")["blocker"]
                        self.assertEqual(blocker["pid"], child.pid)
                        args = {"device": "TC387", "owner": blocker["id"]}
                        result = cli.dispatch("preempt", args, self.fail)
                        manage.assert_not_called()
                        self.assertEqual(result, {"port": port, "pid": child.pid})
                        self.assertEqual(child.wait(timeout=2), -expected)
                finally:
                    if child.poll() is None:
                        child.kill()

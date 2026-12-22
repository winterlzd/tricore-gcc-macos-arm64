"""Local-only ownership checks for the shared daemon and per-core GDB ports."""

import http.client
import os
import signal
import subprocess
import time
from dataclasses import dataclass

from . import daemon
from .core import DEBUG_DEVICES
from .debug import GDB_PORT


@dataclass(frozen=True)
class Listener:
    pid: int
    parent: int
    uid: int
    name: str

    def blocker(self, port, started, activity):
        # A confirmation belongs to one listener and one daemon job.
        return {
            "pid": self.pid,
            "name": self.name,
            "port": port,
            "id": f"{port}:{self.pid}:{self.uid}:{self.name}:{started}:{activity}",
        }


def listeners(ports):
    result = subprocess.run(
        [
            "/usr/sbin/lsof",
            "-nP",
            "+c",
            "0",
            "-a",
            "-iTCP:" + ",".join(map(str, ports)),
            "-sTCP:LISTEN",
            "-FpcuRn",
        ],
        capture_output=True,
        text=True,
        errors="replace",
        timeout=2,
        check=False,
    )
    # lsof exits with 1 when no matching socket exists.
    if result.returncode not in (0, 1) or (result.returncode and result.stderr):
        raise RuntimeError("无法查询调试端口的占用进程。")
    exact, wildcard = {}, {}
    for line in result.stdout.splitlines():
        field, value = line[:1], line[1:]
        if field == "p":
            pid = int(value)
            parent, uid, name = 0, None, None
        elif field == "R":
            parent = int(value)
        elif field == "u":
            uid = int(value)
        elif field == "c":
            name = value
        elif field == "n" and name and uid is not None:
            host, _, number = value.rpartition(":")
            if host not in (daemon.HOST, "*") or not number.isdecimal():
                continue
            table = exact if host == daemon.HOST else wildcard
            table[int(number)] = Listener(pid, parent, uid, name)
    return wildcard | exact


def process(pid):
    result = subprocess.run(
        ["/bin/ps", "-ww", "-p", str(pid), "-o", "lstart=,command="],
        capture_output=True,
        text=True,
        errors="replace",
        timeout=2,
        check=False,
        env={**os.environ, "LC_ALL": "C"},
    )
    # C-locale lstart is the 24-character ctime representation.
    if result.returncode or len(result.stdout) < 25:
        raise RuntimeError("占用进程已变化，请刷新状态。")
    return result.stdout[:24], result.stdout[24:].strip()


def status(device, monitor=False):
    gdb = range(GDB_PORT, GDB_PORT + len(DEBUG_DEVICES[device]["cores"]))
    sockets = listeners([daemon.PORT, *gdb])
    service = sockets.get(daemon.PORT)
    if service:
        started, command = process(service.pid)
        conflict = {
            "running": False,
            "blocker": service.blocker(daemon.PORT, started, "port"),
        }
        # Never send the bearer token to an unrelated service on the same port.
        if service.uid != os.getuid() or not command.endswith(
            ("/aurix daemon serve", " aurix daemon serve")
        ):
            return conflict
    try:
        state = daemon.manage("status", monitor=monitor)
    except (OSError, http.client.HTTPException, ValueError, RuntimeError):
        if not service:
            raise
        return conflict
    if service and state.get("pid") != service.pid:
        return conflict
    if service and state.get("busy"):
        state["blocker"] = service.blocker(
            daemon.PORT, started, state.get("activity") or "busy"
        )
        return state
    for port in gdb:
        owner = sockets.get(port)
        if not owner:
            continue
        if owner.parent == state.get("pid") and owner.name == "openocd":
            continue
        state["blocker"] = owner.blocker(port, process(owner.pid)[0], "port")
        break
    return state


def preempt(device, expected):
    """Resolve the listener again locally. Never accept a caller-supplied kill PID."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        blocker = status(device).get("blocker")
        if not blocker or blocker["id"] != expected:
            raise RuntimeError("设备或端口占用已变化，请刷新后重新确认。")
        port, pid = blocker["port"], blocker["pid"]
        owner = listeners([port]).get(port)
        if not owner or owner.pid != pid:
            raise RuntimeError("端口占用已变化，请刷新后重新确认。")
        if pid <= 1 or pid in (os.getpid(), os.getppid()) or owner.uid != os.getuid():
            raise RuntimeError("无法终止该进程，请手动关闭占用程序。")
        try:
            os.kill(pid, sig)
        except ProcessLookupError:
            pass
        except PermissionError as exc:
            raise RuntimeError("没有权限终止占用进程。") from exc
        deadline = time.monotonic() + 1.5
        while time.monotonic() < deadline:
            time.sleep(0.1)
            current = listeners([port]).get(port)
            if not current:
                return {"pid": pid, "port": port}
            if current != owner:
                raise RuntimeError(f"端口 {port} 已被其他进程占用。")
    raise RuntimeError(f"端口 {port} 仍被占用，请手动关闭占用程序。")

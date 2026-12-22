import hmac
import http.client
import json
import os
import secrets
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import mcp
from .core import ROOT
from .service import Session, offline, prepare

HOST, PORT = "127.0.0.1", 7290
PROTOCOL = 3
HOME = Path.home() / ".aurix"
TOKEN = HOME / "token"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_json(self, payload):
        self.wfile.write(json.dumps(payload).encode() + b"\n")

    def do_GET(self):
        self.send_error(405)

    def do_POST(self):
        if self.headers.get("Origin") or not hmac.compare_digest(
            self.headers.get("Authorization", "").encode(), self.server.auth
        ):
            return self.send_error(403)
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 1048576:
                raise ValueError()
            body = json.loads(self.rfile.read(size))
        except (TypeError, ValueError):
            return self.send_error(400)
        if self.path == "/mcp":

            def run(op, args):
                if not self.server.lock.acquire(blocking=False):
                    raise RuntimeError("Device busy")
                try:
                    self.server.activity = secrets.token_hex(8)
                    if self.server.stopping:
                        raise RuntimeError("Daemon stopping")
                    return self.server.session.execute(
                        op, prepare(op, args, Path.cwd())
                    )
                finally:
                    self.server.activity = None
                    self.server.lock.release()

            result = mcp.rpc(body, run)
            self.send_response(202 if result is None else 200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            if result is not None:
                self.send_json(result)
            return
        if self.path != "/command":
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        server = self.server

        def progress(msg):
            try:
                self.send_json(dict(progress=msg))
            except OSError:
                pass  # Finish the transaction even if the caller disconnected.

        try:
            op = body["op"]
            if op == "status":
                result = dict(
                    running=True,
                    protocol=PROTOCOL,
                    pid=os.getpid(),
                    attached=bool(server.session.target),
                    busy=server.lock.locked(),
                    activity=getattr(server, "activity", None),
                    mcp=f"http://{HOST}:{PORT}/mcp",
                    token_file=str(TOKEN),
                    project=str(Path.cwd()),
                )
                if (body.get("args") or {}).get("monitor") and server.lock.acquire(
                    blocking=False
                ):
                    try:
                        target = server.session.target
                        if (
                            target
                            and target.proc.poll() is None
                            and not server.stopping
                        ):
                            try:
                                result["target"] = target.snapshot()
                            except (OSError, RuntimeError) as exc:
                                # Keep the service reachable for an explicit disconnect.
                                result["monitor_error"] = str(exc)
                    finally:
                        server.lock.release()
            elif not server.lock.acquire(blocking=False):
                raise RuntimeError("Device busy")
            else:
                try:
                    server.activity = secrets.token_hex(8)
                    if op == "stop":
                        server.stopping = True
                        server.session.close()
                        server.shutdown()
                        result = dict(running=False)
                    elif server.stopping:
                        raise RuntimeError("Daemon stopping")
                    else:
                        result = server.session.execute(op, body["args"], progress)
                finally:
                    server.activity = None
                    server.lock.release()
            self.send_json(dict(result=result))
        except Exception as exc:
            self.send_json(dict(error=str(exc)))


def serve():
    with ThreadingHTTPServer((HOST, PORT), Handler) as server:
        server.daemon_threads = False
        server.stopping = False
        server.lock = threading.Lock()
        server.session = Session()
        server.auth = ("Bearer " + TOKEN.read_text().strip()).encode()
        try:
            server.serve_forever(poll_interval=0.05)
        finally:
            server.session.close()


def request(op, args=None, progress=lambda msg: None):
    if not TOKEN.exists():
        raise ConnectionRefusedError("Daemon token missing")
    client = http.client.HTTPConnection(
        HOST, PORT, timeout=6 if op == "status" else 3600
    )
    try:
        client.request(
            "POST",
            "/command",
            json.dumps(dict(op=op, args=args)),
            {"Authorization": "Bearer " + TOKEN.read_text().strip()},
        )
        response = client.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Daemon HTTP {response.status}")
        for line in response:
            item = json.loads(line)
            if "progress" in item:
                progress(item["progress"])
            elif "error" in item:
                raise RuntimeError(item["error"])
            else:
                return item["result"]
        raise RuntimeError("Daemon disconnected")
    finally:
        client.close()


def manage(action, monitor=False):
    try:
        return request("stop" if action == "stop" else "status", {"monitor": monitor})
    except ConnectionRefusedError:
        if action != "start":
            return dict(running=False)
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not TOKEN.exists():
        with TOKEN.open("x") as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(secrets.token_hex(32) + "\n")
    with (HOME / "daemon.log").open("ab") as log:
        proc = subprocess.Popen(
            [sys.executable, ROOT / "bin/aurix", "daemon", "serve"],
            start_new_session=True,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
        )
    for _ in range(60):
        time.sleep(0.05)
        try:
            return request("status")
        except ConnectionRefusedError:
            if proc.poll() is not None:
                break
    raise RuntimeError(f"Cannot start daemon. See {HOME}/daemon.log")


def execute(op, args, progress=lambda msg: None):
    args = prepare(op, args, Path.cwd())
    if offline(op, args):
        return Session().execute(op, args)
    if manage("start").get("protocol") != PROTOCOL:
        raise RuntimeError(
            "Outdated debug service. Finish active work, then run aurix daemon stop and retry."
        )
    return request(op, args, progress)

"""Line-oriented progress for logs, or a single updating line on a TTY."""

import json
import shutil
import sys
from typing import ClassVar


def size(n):
    for unit in ("B", "KiB", "MiB"):
        if n < 1024 or unit == "MiB":
            return f"{n:.2f}".rstrip("0").rstrip(".") + " " + unit
        n /= 1024


def event(**fields):
    print(json.dumps(fields, ensure_ascii=False), flush=True)


class Terminal:
    labels: ClassVar = {
        "halt": "Halt CPUs",
        "scan": "Scan 1/2",
        "rescan": "Scan 2/2",
        "backup": "Backup",
        "erase": "Erase",
        "write": "Write",
        "verify": "Verify",
    }

    def __init__(self, mode, stream=None):
        self.stream = stream or sys.stderr
        self.mode = mode
        self.last = None
        self.width = 0

    def finish(self):
        if self.width:
            print(file=self.stream, flush=True)
            self.width = 0

    def __call__(self, msg):
        if self.mode == "events":
            event(progress=msg)
            return
        if isinstance(msg, str):
            self.finish()
            print(msg, file=self.stream, flush=True)
            return
        phase, done, total = msg["phase"], msg["done"], msg["total"]
        if self.last is None:
            print(
                f"{msg['device']}  ·  PFlash {size(msg['capacity_bytes'])}  ·  "
                f"Image {size(msg['image_bytes'])}",
                file=self.stream,
                flush=True,
            )
        if phase != self.last:
            self.finish()
            self.last = phase
        label = self.labels[phase]
        if total and self.mode == "tui":
            columns = max(1, shutil.get_terminal_size().columns - 1)
            count = f"{size(done)} / {size(total)}"
            percent = f"{100 * done // total:3}%"
            prefix = f"{label:9} {percent} "
            suffix = f" {count}  {msg['detail']}"
            if "bytes_per_second" in msg and columns >= 75:
                suffix = f" {count}  {size(msg['bytes_per_second'])}/s"
            width = max(1, min(36, columns - len(prefix) - len(suffix) - 2))
            filled = done * width // total
            bar = "#" * filled + "-" * (width - filled)
            line = f"{prefix}[{bar}]{suffix}"[:columns]
            print(
                "\r" + line.ljust(min(columns, self.width)),
                end="",
                file=self.stream,
                flush=True,
            )
            self.width = len(line)
        elif not total or done in (0, total):
            detail = f"{size(done)} / {size(total)}" if total else msg["detail"]
            print(f"{label:10} {detail}".rstrip(), file=self.stream, flush=True)

from pathlib import Path

from .core import BOARDS, DEVICES, adapters, load
from .debug import Target, debug
from .flash import transaction


def prepare(op, args, root):
    args = args.copy()
    project = root / "aurix.json"
    board = BOARDS[load(project)["board"]] if project.exists() else {}
    args["adapter"] = args.get("adapter") or board.get("adapter", "miniwiggler-v3")
    args["device"] = args.get("device") or board.get("device")
    for key, default in [
        ("elf", "build/firmware.elf"),
        ("file", "build/firmware.elf"),
        ("output", "build/backups"),
    ]:
        args[key] = str((root / (args.get(key) or default)).resolve())
    return args


def offline(op, args):
    return op == "list" or (
        op == "flash" and args.get("dry_run") and not args.get("live")
    )


class Session:
    target = None

    def close(self):
        if self.target:
            self.target.close()
            self.target = None

    def execute(self, op, args, progress=lambda msg: None):
        if op == "list":
            return dict(adapters=adapters())
        if offline(op, args):
            return transaction(None, DEVICES[args["device"] or "TC264DA"], op, args)
        if op in ("flash", "verify") and not Path(args["file"]).is_file():
            raise ValueError("Missing firmware: " + args["file"])
        if op in ("flash", "verify", "erase"):
            # Reject invalid images and sector selections before USB attach/reset.
            transaction(None, DEVICES[args["device"] or "TC264DA"], op, args)
        if self.target and self.target.proc.poll() is not None:
            self.close()
        if not self.target:
            self.target = Target(args["adapter"])
        t = self.target
        if t.adapter != args["adapter"]:
            raise ValueError("Adapter profile changed. Restart aurix daemon.")
        if args["device"] and args["device"] != t.device["name"]:
            raise ValueError("Target mismatch: " + t.device["name"])
        if op in ("flash", "verify", "backup", "erase"):
            return transaction(t, t.device, op, args, progress)
        return debug(t, op, args)

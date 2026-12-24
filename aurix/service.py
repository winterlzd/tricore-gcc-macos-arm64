from pathlib import Path

from .core import BOARDS, DEBUG_DEVICES, DEVICES, MAPS, adapters, load
from .debug import Target, debug, validate_debug
from .flash import capacity, reference_image, transaction


def check_support(name):
    if name is not None and name not in DEBUG_DEVICES:
        raise ValueError(f"No hardware driver for {name}")


def prepare(op, args, root):
    args = args.copy()
    project = root / "aurix.json"
    board = BOARDS[load(project)["board"]] if project.exists() else {}
    project_device = board.get("device")
    args["adapter"] = args.get("adapter") or board.get("adapter", "miniwiggler-v3")
    args["device"] = args.get("device") or project_device
    if op not in ("status", "flash-map") and not offline(op, args):
        if project_device and project_device != args["device"]:
            raise ValueError(f"Target mismatch: project requires {project_device}")
        check_support(args["device"])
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
            device = MAPS[args["device"] or "TC264DA"]
            if device.get("reference_only"):
                return reference_image(device, args)
            return transaction(None, device, op, args)
        check_support(args.get("device"))
        if "core" in args or op in ("evaluate", "peripheral"):
            device = args.get("device") or (self.target.device["name"] if self.target else "TC264DA")
            validate_debug(op, args, device)
        if self.target and self.target.proc.poll() is not None:
            self.close()
        if (
            op in ("flash", "verify", "backup", "erase", "capacity")
            and self.target
            and self.target.device["name"] not in DEVICES
            and not args.get("device")
        ):
            raise ValueError("Specify --device for PFlash operations on family profiles")
        if op in ("flash", "verify") and not Path(args["file"]).is_file():
            raise ValueError("Missing firmware: " + args["file"])
        if op in ("flash", "verify", "erase"):
            # Reject invalid images and sector selections before USB attach/reset.
            transaction(None, DEBUG_DEVICES[args["device"] or "TC264DA"], op, args)
        if not self.target:
            self.target = Target(args["adapter"], args["device"])
        t = self.target
        if t.adapter != args["adapter"]:
            raise ValueError("Adapter profile changed. Restart aurix daemon.")
        if args["device"] and args["device"] != t.device["name"]:
            raise ValueError("Target mismatch: " + t.device["name"])
        if op in ("flash", "verify", "backup", "erase"):
            return transaction(t, t.device, op, args, progress)
        if op == "capacity":
            return capacity(t)
        return debug(t, op, args)

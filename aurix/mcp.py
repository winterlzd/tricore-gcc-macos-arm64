"""Stateless MCP over Streamable HTTP or newline-delimited stdio."""

import json
import sys

TOOLS = {
    "device_list": ("list", "Enumerate USB probes", ""),
    "device_probe": ("probe", "Identify chip (initial attach resets target)", ""),
    "flash_plan": (
        "flash",
        "Plan PFlash changes, offline unless live=true",
        "file? address? live?",
    ),
    "flash_program": (
        "flash",
        "Back up, program and verify PFlash",
        "file? address? confirm",
    ),
    "flash_verify": ("verify", "Halt and compare firmware", "file? address?"),
    "flash_backup": ("backup", "Halt and back up PFlash twice", "output?"),
    "debug_attach": ("debug", "Start GDB server (initial attach resets target)", ""),
    "debug_halt": ("halt", "Halt CPU0", ""),
    "debug_resume": ("run", "Resume CPU0", ""),
    "debug_breakpoint": ("break", "Set hardware breakpoint", "symbol elf?"),
    "debug_step": ("step", "Single step CPU0", ""),
    "debug_backtrace": ("backtrace", "Read CPU0 GDB backtrace", "elf?"),
    "memory_read": ("read", "Read 1..4096 bytes", "address length"),
    "register_read": ("regs", "Show CPU0 registers", ""),
    "variable_read": ("variable", "Read global symbol bytes", "symbol elf?"),
    "trap_analyze": ("trap", "Read CPU0 fault status and address", ""),
    "reset_reason": ("reset-reason", "Decode SCU or SMM reset status flags", ""),
}
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")


def schema(fields):
    props, required = {}, []
    for field in fields.split():
        key = field.rstrip("?")
        if field == key:
            required.append(key)
        kind = (
            "integer"
            if key in ("address", "length")
            else "boolean"
            if key in ("confirm", "live")
            else "string"
        )
        props[key] = dict(type=kind)
    return dict(
        type="object", properties=props, required=required, additionalProperties=False
    )


def invoke(name, args, run):
    op, _, fields = TOOLS[name]
    spec = schema(fields)
    if (
        not isinstance(args, dict)
        or set(args) - spec["properties"].keys()
        or set(spec["required"]) - args.keys()
    ):
        raise ValueError("Invalid tool arguments")
    for key, value in args.items():
        if (
            type(value)
            is not {"integer": int, "boolean": bool, "string": str}[
                spec["properties"][key]["type"]
            ]
        ):
            raise ValueError("Invalid type for " + key)
    if name == "flash_plan":
        args = dict(args, dry_run=True)
    if name == "flash_program" and args.get("confirm") is not True:
        raise ValueError("flash_program requires confirm=true")
    return run(op, args)


def rpc(req, run):
    if (
        not isinstance(req, dict)
        or req.get("jsonrpc") != "2.0"
        or not isinstance(req.get("method"), str)
    ):
        return dict(
            jsonrpc="2.0", id=None, error=dict(code=-32600, message="Invalid Request")
        )
    if "id" not in req:
        return None
    response = dict(jsonrpc="2.0", id=req["id"])
    method, params = req["method"], req.get("params", {})
    if not isinstance(params, dict):
        return dict(response, error=dict(code=-32602, message="Invalid params"))
    if method == "initialize":
        v = params.get("protocolVersion")
        result = dict(
            protocolVersion=v if v in VERSIONS else VERSIONS[0],
            capabilities={"tools": {}},
            serverInfo=dict(name="aurix", version="0.1.0"),
        )
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = dict(
            tools=[
                dict(name=k, description=d, inputSchema=schema(f))
                for k, (_, d, f) in TOOLS.items()
            ]
        )
    elif method == "tools/call":
        try:
            data = invoke(params["name"], params.get("arguments", {}), run)
            result = dict(
                content=[dict(type="text", text=json.dumps(data))],
                structuredContent=data,
                isError=False,
            )
        except Exception as exc:
            result = dict(content=[dict(type="text", text=str(exc))], isError=True)
    else:
        return dict(response, error=dict(code=-32601, message="Method not found"))
    return dict(response, result=result)


def stdio(run):
    for line in sys.stdin:
        try:
            response = rpc(json.loads(line), run)
        except ValueError:
            response = dict(
                jsonrpc="2.0", id=None, error=dict(code=-32700, message="Parse error")
            )
        if response is not None:
            print(json.dumps(response), flush=True)

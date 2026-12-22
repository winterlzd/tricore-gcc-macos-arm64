"""Exercise both shipped clients without using a developer checkout or user cache."""

import argparse
import json
import os
import platform
from pathlib import Path
import subprocess
import tempfile


def verify(assets, root, online):
    app = root / "TricoreKit.app"
    backend = app / "Contents/Resources/Backend"
    cli = root / "aurix-cli"
    sdk = assets / "aurix-sdk-macos-arm64.tar.gz"
    env = dict(os.environ, HOME=str(root), ZDOTDIR=str(root), SHELL="/bin/zsh",
               PYTHONDONTWRITEBYTECODE="1", PATH="/usr/bin:/bin:/usr/sbin:/sbin")
    for key in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "TRICORE_TOOLCHAIN_ROOT", "ILLD_ROOT"):
        env.pop(key, None)

    def run(*args, cwd=root, **kwargs):
        return subprocess.run(args, env=env, cwd=cwd, check=True, text=True, **kwargs)

    run("ditto", "-xk", assets / "TricoreKit-macos-arm64.zip", root)
    run("codesign", "--verify", "--deep", "--strict", app)
    installed = root / ".local/share/aurix"

    def invoke(client, *args, cwd=root):
        try:
            result = run(client / "bin/aurix", *args, "--json", cwd=cwd, stdout=subprocess.PIPE)
        except subprocess.CalledProcessError as exc:
            print(exc.stdout, flush=True)
            raise
        return json.loads(result.stdout)

    # Before publication serve just the candidate SDK from disk. Keep the client's
    # normal checksum, extraction, cache handling and official CMake download.
    if not online:
        curl = root / "curl"
        curl.write_text('''#!/bin/bash
if [[ ${!#} == "https://github.com/winterlzd/tricore-gcc-macos-arm64/releases/download/$VERSION/aurix-sdk-macos-arm64.tar.gz" ]]; then
    exec cp "$SDK_ARCHIVE" "${@: -2:1}"
fi
exec /usr/bin/curl "$@"
''')
        curl.chmod(0o755)
        import plistlib
        version = plistlib.loads((app / "Contents/Info.plist").read_bytes())["CFBundleShortVersionString"]
        env.update(PATH=str(root) + ":" + env["PATH"], SDK_ARCHIVE=str(sdk), VERSION="v" + version)
    # Start with only the application, then install the CLI and reuse its cache.
    result = run(backend / "bin/aurix", "--events", "setup", stdout=subprocess.PIPE)
    events = [json.loads(line) for line in result.stdout.splitlines()]
    stages = {e["progress"]["stage"] for e in events if isinstance(e.get("progress"), dict)}
    if installed.exists() or not {"download", "checksum", "extract"}.issubset(stages):
        raise RuntimeError("Standalone GUI setup did not report the SDK download")
    run("tar", "-xzf", assets / "aurix-cli.tar.gz")
    run("bash", cli / "install.sh")
    for client in (backend, installed):
        if (client / "aurix/sdk.py").read_bytes() != (assets / "sdk.py").read_bytes():
            raise RuntimeError(f"Incorrect SDK pin in {client}")
    cached = run(installed / "bin/aurix", "--events", "setup", stdout=subprocess.PIPE)
    if any("progress" in json.loads(line) for line in cached.stdout.splitlines()):
        raise RuntimeError("CLI missed the shared SDK cache")
    tools = invoke(installed, "doctor")["tools"]
    if not all(tools.values()) or tools != invoke(backend, "doctor")["tools"]:
        raise RuntimeError(f"Missing or inconsistent tools: {tools}")
    run(tools["gdb"], "--version")
    run(tools["openocd"], "-c", "adapter driver miniwiggler; version; shutdown")
    if os.environ.get("GITHUB_ACTIONS") and int(platform.mac_ver()[0].split(".")[0]) >= 26:
        with subprocess.Popen([app / "Contents/MacOS/TricoreKit"], cwd=root, env=env) as gui:
            try:
                status = gui.wait(timeout=8)
            except subprocess.TimeoutExpired:
                gui.terminate()
                print("Packaged TricoreKit launched on", platform.mac_ver()[0], flush=True)
            else:
                raise RuntimeError(f"TricoreKit exited at startup with status {status}")
    for board in sorted((cli / "boards").glob("tc*.yaml")):
        project = root / ("工程 " + board.stem)
        invoke(installed, "new", project, "--board", board.stem)
        invoke(installed, "build", cwd=project)
        elf = invoke(installed, "flash", "--dry-run", cwd=project)
        hex_report = invoke(backend, "flash", "build/firmware.hex", "--dry-run", cwd=project)
        if elf != hex_report or elf["mode"] != "offline" or not elf["image_bytes"]:
            raise RuntimeError(f"Invalid or inconsistent offline reports for {board.stem}")
        print(board.stem, elf["image_bytes"], "bytes", flush=True)
    run("codesign", "--verify", "--deep", "--strict", app)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assets", type=Path)
    parser.add_argument("--online", action="store_true", help="Download the published SDK")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        verify(args.assets.resolve(), Path(temp).resolve(), args.online)

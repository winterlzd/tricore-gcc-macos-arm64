"""User-local installation. Also executed directly by install.sh."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HOME = Path.home()
APP = HOME / ".local/share/aurix"
CACHE = HOME / "Library/Caches/aurix"
RECEIPT = APP / ".aurix-install.json"
BLOCK = b"""# >>> aurix CLI >>>
case ":$PATH:" in
    *":$HOME/.local/share/aurix/bin:"*) ;;
    *) export PATH="$HOME/.local/share/aurix/bin:$PATH" ;;
esac
# <<< aurix CLI <<<
"""


def profiles():
    if Path(os.environ.get("SHELL", "")).name == "bash":
        login = (HOME / name for name in (".bash_profile", ".bash_login", ".profile"))
        return [
            HOME / ".bashrc",
            next((p for p in login if p.exists()), HOME / ".bash_profile"),
        ]
    return [Path(os.environ.get("ZDOTDIR") or HOME).absolute() / ".zshrc"]


def receipt():
    if APP.is_symlink() or (APP.exists() and not RECEIPT.is_file()):
        raise ValueError(f"Refusing to replace unmanaged directory: {APP}")
    return json.loads(RECEIPT.read_text()) if RECEIPT.exists() else {}


def install():
    source = Path(__file__).resolve().parents[1]
    files = receipt()
    APP.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=APP.parent) as tmp:
        stage = Path(tmp) / "app"
        for folder in ("aurix", "adapters", "boards", "devices", "templates", "cmake"):
            shutil.copytree(
                source / folder,
                stage / folder,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"),
            )
        if (source / "driver/direct/bin/openocd").is_file():
            shutil.copytree(source / "driver", stage / "driver")
        (stage / "bin").mkdir()
        shutil.copy2(source / "bin/aurix", stage / "bin/aurix")
        (stage / "bin/aurix").chmod(0o755)
        shutil.copy2(source / "LICENSE", stage)
        subprocess.run(
            [stage / "bin/aurix", "--help"], stdout=subprocess.DEVNULL, check=True
        )

        changes = {}
        for path in profiles():
            previous = path.read_bytes() if path.exists() else b""
            if BLOCK in previous:
                continue
            newline = bool(previous and not previous.endswith(b"\n"))
            files[str(path)] = {"created": not path.exists(), "newline": newline}
            changes[path] = (b"\n" if newline else b"") + BLOCK
        (stage / RECEIPT.name).write_text(json.dumps(files) + "\n")
        old = Path(tmp) / "previous"
        upgrading = APP.exists()
        if upgrading:
            APP.rename(old)
        try:
            stage.rename(APP)
        except OSError:
            if old.exists():
                old.rename(APP)
            raise
        for path, content in changes.items():
            with path.open("ab") as stream:
                stream.write(content)
    print(f"Installed {APP}/bin/aurix")
    if upgrading:
        print(
            "If the daemon is running, finish debugging and run aurix daemon stop. "
            "The next online command will load the updated code."
        )
    print(
        'Open a new terminal or run: export PATH="$HOME/.local/share/aurix/bin:$PATH"'
    )


def uninstall():
    from . import daemon

    files = receipt()
    if CACHE.is_symlink() or (
        CACHE.exists() and not (CACHE / ".aurix-cache").is_file()
    ):
        raise ValueError(f"Refusing to delete unmanaged directory: {CACHE}")
    daemon.manage("stop")
    for filename, info in files.items():
        path = Path(filename)
        if not path.exists():
            continue
        content = path.read_bytes()
        if BLOCK not in content:
            continue
        added = (
            b"\n" + BLOCK
            if info["newline"] and content.endswith(b"\n" + BLOCK)
            else BLOCK
        )
        remaining = content.replace(added, b"", 1)
        if not remaining and info["created"] and not path.is_symlink():
            path.unlink()
        else:
            path.write_bytes(remaining)
    if CACHE.exists():
        shutil.rmtree(CACHE)
    if daemon.HOME.is_dir() and not daemon.HOME.is_symlink():
        for path in (daemon.TOKEN, daemon.HOME / "daemon.log"):
            path.unlink(missing_ok=True)
        if not any(daemon.HOME.iterdir()):
            daemon.HOME.rmdir()
    if APP.exists():
        shutil.rmtree(APP)
    return {
        "uninstalled": True,
        "cache": str(CACHE),
        "profiles": list(files),
        "message": "Open a new terminal to refresh PATH.",
    }


if __name__ == "__main__":
    try:
        install()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"aurix install: {error}")

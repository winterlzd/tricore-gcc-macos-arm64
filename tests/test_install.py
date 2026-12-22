import hashlib
import io
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aurix import core, packages
from aurix.terminal import Terminal


class InstallationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name) / "用户 home"
        self.home.mkdir()
        self.app = self.home / ".local/share/aurix"
        self.cli = self.app / "bin/aurix"
        self.cache = self.home / "Library/Caches/aurix"
        self.env = dict(os.environ, HOME=str(self.home), SHELL="/bin/zsh")
        self.env.pop("ZDOTDIR", None)

    def run_cli(self, *cmd, check=True):
        return subprocess.run(
            cmd,
            env=self.env,
            cwd=self.home,
            capture_output=True,
            text=True,
            check=check,
        )

    def test_install_upgrade_and_uninstall(self):
        profile = self.home / ".zshrc"
        profile.write_bytes(b"export KEEP=1")
        for _ in range(2):
            result = self.run_cli(core.ROOT / "install.sh")
            self.assertIn("Installing aurix  [####################] 100%", result.stderr)
        self.assertEqual(profile.read_text().count("# >>> aurix CLI >>>"), 1)
        self.assertFalse(self.cache.exists())
        self.assertFalse((self.app / "tools").exists())
        for folder in (self.app, self.cache):
            result = self.run_cli(
                self.cli,
                "new",
                folder / "project",
                "--board",
                "seekfree-tc264",
                "--json",
                check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("outside", json.loads(result.stdout)["error"])
            self.assertFalse(self.cache.exists())
        found = self.run_cli("bash", "-c", 'source "$HOME/.zshrc"; command -v aurix')
        self.assertEqual(Path(found.stdout.strip()), self.cli)
        self.cache.mkdir(parents=True)
        (self.cache / ".aurix-cache").touch()
        for file in packages.SDK_FILES:
            target = self.cache / packages.SDK.name / file
            target.parent.mkdir(parents=True, exist_ok=True)
            target.touch()
        cmake = self.cache / packages.CMAKE.name / packages.CMAKE_BIN
        cmake.parent.mkdir(parents=True)
        cmake.touch()
        project = self.home / "project"
        result = self.run_cli(
            self.cli,
            "new",
            project,
            "--board",
            "seekfree-tc264",
            "--no-board-library",
            "--json",
        )
        self.assertEqual(json.loads(result.stdout)["board"], "seekfree-tc264")
        launch = json.loads((project / ".vscode/launch.json").read_text())
        self.assertIn(str(self.cache), launch["configurations"][0]["miDebuggerPath"])
        result = self.run_cli(self.cli, "uninstall", "--json")
        self.assertTrue(json.loads(result.stdout)["uninstalled"])
        self.assertFalse(self.app.exists())
        self.assertFalse(self.cache.exists())
        self.assertTrue((project / "main.c").is_file())
        self.assertEqual(profile.read_bytes(), b"export KEEP=1")

    def test_bash_profiles_and_unmanaged_data(self):
        self.env["SHELL"] = "/bin/bash"
        profile = self.home / ".profile"
        profile.write_text("# original\n")
        self.run_cli(core.ROOT / "install.sh")
        self.assertFalse((self.home / ".bash_profile").exists())
        self.assertIn("aurix", profile.read_text())
        self.cache.mkdir(parents=True)
        other = self.cache / "keep"
        other.touch()
        self.assertNotEqual(
            self.run_cli(self.cli, "uninstall", check=False).returncode, 0
        )
        self.assertTrue(other.is_file())
        self.cache.rename(self.home / "other")
        self.run_cli(self.cli, "uninstall")
        self.assertFalse((self.home / ".bashrc").exists())
        self.assertEqual(profile.read_text(), "# original\n")

    def test_package_progress(self):
        headers = self.home / "headers"
        redirect = b"HTTP/2 302\r\nContent-Length: 42\r\n\r\n"
        headers.write_bytes(redirect + b"HTTP/2 200\r\ncontent-length: 1024\r\n\r\n")
        self.assertEqual(packages.response_info(headers), (200, 1024))
        headers.write_bytes(redirect + b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n")
        self.assertEqual(packages.response_info(headers), (200, 0))
        stream = io.StringIO()
        render = Terminal("tui", stream)
        for name in ("sdk.tar.gz", "cmake.tar.gz", "driver.c"):
            for count in (0, 512, 1024):
                render(dict(phase="package", detail=name, stage="download", done=count,
                            total=1024 if count else 0, bytes_per_second=count))
            render(dict(phase="package", detail=name, stage="checksum", done=1024, total=1024))
        self.assertEqual(stream.getvalue().count("50% [##########----------]"), 3)
        self.assertEqual(stream.getvalue().count("100% [####################]"), 3)
        self.assertNotIn("PFlash", stream.getvalue())

    def test_release_download_retries_cached_404(self):
        curl = self.home / "curl"
        curl.write_text(r'''#!/bin/bash
while [[ $# -gt 1 ]]; do
    case "$1" in
        -D) headers=$2 ;;
        -o) target=$2 ;;
    esac
    shift
done
echo "$1" >> "$0.log"
if [[ $1 == *'?download=1' ]]; then
    printf 'HTTP/2 200\r\n\r\n' > "$headers"
    printf sdk > "$target"
else
    printf 'HTTP/2 404\r\nContent-Length: 9\r\n\r\n' > "$headers"
fi
''')
        curl.chmod(0o755)
        target = self.home / "download.tar.gz"
        digest = hashlib.sha256(b"sdk").hexdigest()
        updates = []
        with patch.dict(os.environ, PATH=str(self.home)):
            packages.download(packages.SDK_URL, target, digest, updates.append)
        self.assertEqual(
            (self.home / "curl.log").read_text().splitlines(),
            [packages.SDK_URL, packages.SDK_URL + "?download=1"],
        )
        self.assertEqual(updates[-1]["stage"], "checksum")
        self.assertEqual(updates[-1]["detail"], "aurix-sdk-macos-arm64.tar.gz")

    def test_download_failure_reports_cause(self):
        target = self.home / "download.tar.gz"
        for result, message, attempts in [
            ((0, 404), "HTTP 404", 2),
            ((22, 403), "HTTP 403", 1),
            ((6, 0), "curl exit 6", 1),
            ((0, 200), "no file", 1),
        ]:
            with (
                self.subTest(result=result),
                patch.object(packages, "_curl", return_value=result) as curl,
            ):
                with self.assertRaisesRegex(RuntimeError, message):
                    packages.download(packages.SDK_URL, target, "", lambda event: None)
                self.assertEqual(curl.call_count, attempts)

    def test_cache_reuse_and_repair(self):
        sdk = self.cache / "sdk"
        archive = self.home / "sdk.tar.gz"
        source = self.home / "file"
        source.write_bytes(b"source")
        with tarfile.open(archive, "w:gz") as tar:
            tar.add(source, "root/tool")
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        library = ("repo", "commit", "", {"header.h": digest})
        calls = []

        def fake_transfer(url, target, report):
            calls.append(url)
            shutil.copyfile(archive if url == packages.SDK_URL else source, target)
            report(1, target.stat().st_size)

        with (
            patch.multiple(
                packages,
                CACHE=self.cache,
                SDK=sdk,
                SDK_SHA=hashlib.sha256(archive.read_bytes()).hexdigest(),
                SDK_FILES=["tool"],
                LIBRARIES={"longqiu": library},
                cmake=lambda: Path("cmake"),
            ),
            patch.object(packages, "transfer", fake_transfer),
        ):
            project = self.home / "one"
            updates = []
            core.new(project, "longqiu-tc264", progress=updates.append)
            self.assertEqual([u["stage"] for u in updates],
                             ["download", "download", "download", "checksum", "extract",
                              "download", "download", "download", "checksum"])
            self.assertEqual(updates[1]["done"], 1)
            self.assertEqual(updates[2]["done"], archive.stat().st_size)
            self.assertEqual(
                json.loads((project / "aurix.json").read_text())["library"], "longqiu"
            )
            core.new(self.home / "two", "longqiu-tc264")
            self.assertEqual(len(calls), 2)
            (self.cache / "longqiu-commit/header.h").unlink()
            source.write_bytes(b"corrupt")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                core.new(self.home / "three", "longqiu-tc264")
            self.assertFalse((self.home / "three").exists())
            source.write_bytes(b"source")
            core.new(self.home / "three", "longqiu-tc264")
            self.assertEqual(calls.count(packages.SDK_URL), 1)
            self.assertEqual(len(calls), 4)

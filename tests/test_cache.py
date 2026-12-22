import fcntl
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aurix import cli, packages


class PackageCacheTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cache = Path(temp.name) / "cache"
        override = patch.object(packages, "CACHE", self.cache)
        override.start()
        self.addCleanup(override.stop)
        self.marker = self.cache / ".aurix-cache"
        self.sdk = self.cache / packages.SDK.name

    def test_only_named_packages(self):
        self.assertEqual(packages.cache_info()["packages"], [])
        self.assertFalse(self.cache.exists())
        self.sdk.mkdir(parents=True)
        (self.sdk / "tool").write_bytes(b"1234")
        self.marker.touch()
        extra = self.cache / "other"
        extra.mkdir()
        (extra / "file").write_bytes(b"keep")
        self.assertEqual(
            packages.cache_info()["packages"], [{"name": self.sdk.name, "size": 4}]
        )
        for invalid in ("../other", "other", "", str(self.sdk)):
            with self.assertRaises(ValueError):
                packages.cache_info(invalid)
        self.assertEqual(packages.cache_info(self.sdk.name)["packages"], [])
        self.assertFalse(self.sdk.exists())
        self.assertTrue(self.marker.is_file())
        self.assertEqual((extra / "file").read_bytes(), b"keep")

    def test_unmanaged_and_symlinked_directories(self):
        self.cache.mkdir()
        with self.assertRaises(ValueError):
            packages.cache_info(self.sdk.name)
        self.marker.touch()
        outside = self.cache.parent / "outside"
        outside.mkdir()
        self.sdk.symlink_to(outside)
        with self.assertRaises(ValueError):
            packages.cache_info(self.sdk.name)
        self.assertTrue(outside.is_dir())
        self.cache.rename(outside / "original")
        self.cache.symlink_to(outside / "original")
        with self.assertRaises(ValueError):
            packages.cache_info(self.sdk.name)

    def test_busy_package_cache(self):
        self.sdk.mkdir(parents=True)
        self.marker.touch()
        fd = os.open(self.cache, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            with self.assertRaisesRegex(RuntimeError, "busy"):
                packages.cache_info(self.sdk.name)
        finally:
            os.close(fd)
        self.assertTrue(self.sdk.is_dir())

    @patch("aurix.cli.daemon.manage", return_value={"running": True})
    def test_service_blocks_removal(self, service):
        self.sdk.mkdir(parents=True)
        self.marker.touch()
        with self.assertRaisesRegex(RuntimeError, "debug service"):
            cli.dispatch("cache", {"remove": self.sdk.name}, None)
        service.assert_called_once_with("status")
        self.assertTrue(self.sdk.is_dir())

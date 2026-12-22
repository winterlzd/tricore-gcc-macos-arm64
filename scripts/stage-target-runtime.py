"""Reuse only bare-metal libraries and headers from the matching GCC 13.4.1 build."""

import argparse
import hashlib
from pathlib import Path
import subprocess
import tarfile


URL = (
    "https://github.com/winterlzd/tricore-gcc-macos-arm64/releases/download/"
    "tricore1/tricore-gcc-13.4.1-macos-arm64-portable.tar.gz"
)
SHA256 = "f6d7c51def8cd7abe91450ef0596899c860438d5bc79e4ac42e436cf0ed475a6"
GCC = "lib/gcc/tricore-elf/13.4.1/"


def target_file(name):
    if name.startswith(("tricore-elf/include/", "tricore-elf/lib/", "tricore-elf/libos.src/")):
        return True
    return name.startswith(GCC) and not name.startswith(
        tuple(GCC + sub for sub in ("include/", "include-fixed/", "plugin/"))
    )


def install(archive, prefix):
    if not archive.exists():
        archive.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["curl", "-qfsSL", "--retry", "3", "-o", archive, URL], check=True)
    digest = hashlib.sha256()
    with archive.open("rb") as stream:
        for block in iter(lambda: stream.read(1048576), b""):
            digest.update(block)
    if digest.hexdigest() != SHA256:
        raise ValueError("Unexpected target runtime archive")
    with tarfile.open(archive) as bundle:
        for member in bundle:
            if not member.isfile() or not member.name.startswith("tricore/"):
                continue
            name = member.name.removeprefix("tricore/")
            if not target_file(name):
                continue
            dest = prefix / name
            if not dest.resolve().is_relative_to(prefix.resolve()):
                raise ValueError(name)
            if dest.exists():
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            with bundle.extractfile(member) as src:
                dest.write_bytes(src.read())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefix", type=Path)
    parser.add_argument("--archive", type=Path, default=Path(".toolchain-build/target-runtime.tar.gz"))
    args = parser.parse_args()
    install(args.archive, args.prefix)

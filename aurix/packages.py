"""Pinned macOS SDK and AURIX project dependencies."""

import fcntl
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from .install import CACHE
from .sdk import SDK_SHA, SDK_VERSION

ROOT = Path(__file__).resolve().parents[1]
SDK = CACHE / f"sdk-{SDK_VERSION}-{SDK_SHA[:12]}"
SDK_URL = (
    "https://github.com/winterlzd/tricore-gcc-macos-arm64/releases/download/"
    f"{SDK_VERSION}/aurix-sdk-macos-arm64.tar.gz"
)
SDK_COMPONENTS = {
    "tools/tricore": (
        "bin/tricore-elf-gcc",
        "bin/tricore-elf-objcopy",
        "bin/tricore-elf-objdump",
        "bin/tricore-elf-nm",
    ),
    "tools/aurix/bin/tricore-elf-gdb": ("",),
    "tools/aurix/bin/aurix-usb": ("",),
    "tools/aurix/direct/bin/openocd": ("",),
    "build/illd": tuple(
        path
        for family in ("TC22A", "TC23A", "TC26B", "TC27D", "TC29B")
        for path in (
            f"src/{family}/BaseSw/iLLD/{family}/Tricore/Port/Std/IfxPort.c",
            f"examples/BaseFramework_{family}/0_Src/AppSw/CpuGeneric/Config/Ifx_Cfg.h",
        )
    ),
}
SDK_FILES = [
    Path(base) / file for base, files in SDK_COMPONENTS.items() for file in files
]
CMAKE = CACHE / "cmake-4.1.2"
CMAKE_BIN = "CMake.app/Contents/bin/cmake"
CMAKE_URL = "https://github.com/Kitware/CMake/releases/download/v4.1.2/cmake-4.1.2-macos-universal.tar.gz"
CMAKE_SHA = "3be85f5b999e327b1ac7d804cbc9acd767059e9f603c42ec2765f6ab68fbd367"

# Same Infineon revisions as scripts/extract-flash-maps.py. Only board examples
# need these sources. Legacy bare-metal projects remain independent of them.
ILLD_ARCHIVES = {
    "3": (
        "0ac35954997fc5045f25f477c29c169bd4dd23da",
        "030988c525fca19864bcb9de9dc74da59f47249996170d07305c0b6a7e8ec990",
        "src/BaseSw/iLLD/TC3xx/Tricore/Scu/Std/IfxScuCcu.c",
    ),
    "4": (
        "b5996df6bd1cf471040cb18a1c40191a0123cab3",
        "f4224867b24dfcd5341859066a3074a1c3effe01e8fd1e3cef47948464e81b2a",
        "src/Libraries/iLLD/TC4xx/CpuGeneric/Clock/Std/IfxClock.c",
    ),
}


def illd_folder(generation):
    return CACHE / f"illd-tc{generation}x-{ILLD_ARCHIVES[generation][0][:12]}"

# Fetch only the sources used by cmake/car-libraries.cmake, excluding example
# firmware, prebuilt objects and vendor startup code.
LIBRARIES = {
    "seekfree": (
        "3156840672/Seekfree_TC264_Opensource_Library",
        "d268f610bbfd8e32e1a40124c7a81fbe24da86d9",
        "",
        {
            "libraries/zf_common/zf_common_fifo.c": "fd0ea48cae3a4d6b7313ff7ebf94107d5664597e611f2c0d5a889c9e9961b7ad",
            "libraries/zf_common/zf_common_fifo.h": "52fc49e04d808d88db99c03b2210598af78dba94c0fc8fd6036399cbd293e7b8",
            "libraries/zf_common/zf_common_typedef.h": "c21ba9ca8d462191e71715a79eb44ebba4e523541a5be55f54132625fc2487c5",
            "libraries/zf_driver/zf_driver_gpio.c": "2e4a9beae1bbe6dc0ba304907c129620d681f7d70f8ece161bf53d9d9e1114da",
            "libraries/zf_driver/zf_driver_gpio.h": "07009e4ad27c41266086e8f16f58cd00d6978b4ff8e58f99d450f434a260f5bb",
        },
    ),
    "longqiu": (
        "czc13611858691/LQ_TC264DA",
        "0ec20cd424a3b55b59c586810e3b3418aef8e0b5",
        "02_Src/1_LQ_TC264DA_TestGPIO_LED/src/AppSw/Tricore/Driver/",
        {
            "LQ_GPIO.h": "4f39063b9fefdae0ad9345eefee73854b4fc956670821b519ef9de4bac71450b"
        },
    ),
}


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def complete(folder, files):
    for name in files:
        path = folder / name
        if not path.is_file() or (
            isinstance(files, dict) and sha256(path) != files[name]
        ):
            return False
    return True


def sdk_path(relative):
    # Preserve individually built tools in a development checkout.
    local = ROOT / relative
    return local if complete(local, SDK_COMPONENTS[relative]) else SDK / relative


def cmake():
    system = shutil.which("cmake")
    if system:
        output = subprocess.run(
            [system, "--version"], check=False, capture_output=True, text=True
        )
        version = re.match(r"cmake version (\d+)\.(\d+)", output.stdout)
        if version and tuple(map(int, version.groups())) >= (3, 20):
            return Path(system)
    return CMAKE / CMAKE_BIN


def response_info(headers):
    # curl records every redirect and retry. Only the final successful response
    # describes the file on disk. Never forward cookies or signed URLs to clients.
    response = re.split(rb"(?m)^HTTP/", headers.read_bytes())[-1]
    match = re.match(rb"\S+ (\d{3})\b", response)
    status = int(match[1]) if match else 0
    if not 200 <= status < 300:
        return status, 0
    length = re.search(rb"(?im)^content-length:[ \t]*(\d+)\s*$", response)
    return status, int(length[1]) if length else 0


def _curl(url, target, report):
    with tempfile.NamedTemporaryFile(dir=target.parent) as temp:
        headers = Path(temp.name)
        args = ["curl", "-q", "-fsL", "--proto", "=https", "--retry", "2",
                "--connect-timeout", "20", "-D", headers, "-o", target, url]
        with subprocess.Popen(args) as process:
            try:
                while True:
                    try:
                        code = process.wait(timeout=0.15)
                        break
                    except subprocess.TimeoutExpired:
                        try:
                            size = target.stat().st_size
                        except FileNotFoundError:
                            continue
                        _, total = response_info(headers)
                        report(size, total)
            finally:
                if process.poll() is None:
                    process.terminate()
        status, _ = response_info(headers)
        return code, status


def transfer(url, target, report):
    # macOS curl with --retry can exit 0 on HTTP errors without writing a file.
    code, status = _curl(url, target, report)
    if status == 404 and url in (SDK_URL, CMAKE_URL):
        # A GitHub release URL can retain a cached 404 from before publication.
        code, status = _curl(url + "?download=1", target, report)
    if status >= 400:
        raise RuntimeError(f"Download failed (HTTP {status}): {url}")
    if code:
        raise RuntimeError(f"Download failed (curl exit {code}): {url}")
    if not target.is_file():
        raise RuntimeError(f"Download produced no file: {url}")


def download(url, target, expected, progress):
    name = url.rsplit('/', 1)[-1]
    target.parent.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()

    def report(done, total, stage="download"):
        elapsed = max(0.001, time.monotonic() - start)
        progress(dict(phase="package", detail=name, stage=stage, done=done,
                      total=total, bytes_per_second=int(done / elapsed)))

    report(0, 0)
    transfer(url, target, report)
    size = target.stat().st_size
    report(size, size)
    report(size, size, "checksum")
    if sha256(target) != expected:
        raise ValueError(f"SHA-256 mismatch: {url}")


def ensure(folder, files, progress, archive=None, base_url=None):
    if complete(folder, files):
        return
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        stage = Path(tmp) / "package"
        stage.mkdir()
        if archive:
            url, digest = archive
            bundle = Path(tmp) / "download.tar.gz"
            download(url, bundle, digest, progress)
            size = bundle.stat().st_size
            progress(dict(phase="package", detail=url.rsplit('/', 1)[-1], stage="extract",
                          done=size, total=size))
            subprocess.run(
                ["tar", "-xzf", bundle, "-C", stage, "--strip-components=1"], check=True
            )
        else:
            for name, digest in files.items():
                download(base_url + name, stage / name, digest, progress)
        if not complete(stage, files):
            raise ValueError(f"Incomplete package: {folder.name}")
        if folder.exists():
            folder.rename(Path(tmp) / "incomplete")
        stage.rename(folder)


def prepare(library, progress, generation=None):
    if library and library not in LIBRARIES:
        raise ValueError(f"Unknown board library: {library}")
    executable = cmake()
    if CACHE.is_symlink():
        raise ValueError(f"Refusing symlinked cache: {CACHE}")
    CACHE.mkdir(parents=True, exist_ok=True)
    fd = os.open(CACHE, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        marker = CACHE / ".aurix-cache"
        if not marker.exists():
            if any(CACHE.iterdir()):
                raise ValueError(f"Refusing to use unmanaged directory: {CACHE}")
            marker.touch()
        if not complete(ROOT, SDK_FILES):
            ensure(SDK, SDK_FILES, progress, archive=(SDK_URL, SDK_SHA))
        if executable == CMAKE / CMAKE_BIN:
            ensure(CMAKE, [CMAKE_BIN], progress, archive=(CMAKE_URL, CMAKE_SHA))
        if generation in ILLD_ARCHIVES:
            commit, digest, source = ILLD_ARCHIVES[generation]
            url = f"https://codeload.github.com/Infineon/illd_release_tc{generation}x/tar.gz/{commit}"
            ensure(illd_folder(generation), [source], progress, archive=(url, digest))
        folder = None
        if library:
            repo, commit, subdir, files = LIBRARIES[library]
            folder = CACHE / f"{library}-{commit[:12]}"
            ensure(
                folder,
                files,
                progress,
                base_url=f"https://raw.githubusercontent.com/{repo}/{commit}/{subdir}",
            )
        return executable, folder
    finally:
        os.close(fd)


def cache_info(remove=None):
    """Only manage pinned packages, under the same directory lock as prepare."""
    packages = [SDK.name, CMAKE.name] + [
        f"{name}-{commit[:12]}" for name, (_, commit, _, _) in LIBRARIES.items()
    ]
    packages.extend(illd_folder(g).name for g in ILLD_ARCHIVES)
    if remove is not None and remove not in packages:
        raise ValueError("Unknown cache package")
    result = dict(path=str(CACHE), packages=[])
    if not CACHE.exists() and not CACHE.is_symlink():
        return result
    marker = CACHE / ".aurix-cache"
    if CACHE.is_symlink() or marker.is_symlink() or not marker.is_file():
        raise ValueError("Unmanaged cache directory")
    fd = os.open(CACHE, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        lock = fcntl.LOCK_EX if remove else fcntl.LOCK_SH
        try:
            fcntl.flock(fd, lock | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Package cache is busy") from None
        for name in packages:
            folder = CACHE / name
            if folder.is_symlink() or not folder.is_dir():
                if name == remove:
                    raise ValueError("Unknown cache package")
                continue
            if name == remove:
                shutil.rmtree(folder)
                continue
            size = sum(
                (Path(root) / file).lstat().st_size
                for root, _, files in os.walk(folder)
                for file in files
            )
            result["packages"].append(dict(name=name, size=size))
        return result
    finally:
        os.close(fd)

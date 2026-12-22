"""Strict firmware readers. Store each page as (bytes, byte-validity mask)."""

import struct
import tempfile
import zlib
from pathlib import Path

from .core import PREFIX, command

PAGE = 32
BASE = 0xA0000000
END = BASE + 0x280000


def records(text, srec):
    upper = count = 0
    done = False
    for line in text.splitlines():
        if not line.strip():
            continue
        if done:
            raise ValueError("Data after EOF")
        if srec:
            if not line.startswith("S") or line[1:2] not in list("012356789"):
                raise ValueError("Invalid S-record type")
            kind = int(line[1])
            n = [2, 2, 3, 4, 0, 2, 3, 4, 3, 2][kind]
            raw = bytes.fromhex(line[2:])
            if len(raw) < n + 2 or len(raw) != raw[0] + 1 or sum(raw) % 256 != 255:
                raise ValueError("Invalid S-record length/checksum")
            addr = int.from_bytes(raw[1 : n + 1], "big")
            if kind in (1, 2, 3):
                count += 1
                yield addr, raw[n + 1 : -1]
            elif kind and (len(raw) != n + 2 or (kind in (5, 6) and addr != count)):
                raise ValueError("Invalid S-record count/termination")
            done = kind >= 7
        else:
            raw = bytes.fromhex(line[1:])
            if (
                line[0] != ":"
                or len(raw) < 5
                or len(raw) != raw[0] + 5
                or sum(raw) % 256
            ):
                raise ValueError("Invalid Intel HEX length/checksum")
            addr = int.from_bytes(raw[1:3], "big")
            kind, data = raw[3], raw[4:-1]
            if kind == 0:
                yield upper + addr, data
            elif addr or len(data) != {1: 0, 2: 2, 3: 4, 4: 2, 5: 4}.get(kind):
                raise ValueError("Invalid Intel HEX record")
            elif kind in (2, 4):
                upper = int.from_bytes(data, "big") << (16 if kind == 4 else 4)
            done = kind == 1
    if not done:
        raise ValueError("Missing EOF")


def segments(path, address, capacity=END - BASE):
    ext = path.suffix.lower()
    if ext == ".bin":
        if address is None:
            raise ValueError("BIN requires --address")
        if path.stat().st_size > capacity:
            raise ValueError("BIN larger than target PFlash")
        yield address, memoryview(path.read_bytes())
        return
    if address is not None:
        raise ValueError("--address only applies to BIN")
    if ext == ".elf":
        with path.open("rb") as f:
            header = f.read(20)
        if header[:6] != b"\x7fELF\x01\x01" or header[16:] != b"\x02\0\x2c\0":
            raise ValueError("Expected TriCore ELF32 executable")
        # objcopy uses section LMAs and excludes ELF headers and NOLOAD RAM.
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "image.hex"
            command([PREFIX + "objcopy", "-O", "ihex", path.resolve(), out])
            yield from records(out.read_text(), False)
    elif ext in (".hex", ".ihex", ".s19", ".srec", ".s28", ".s37", ".mot"):
        yield from records(path.read_text(), ext not in (".hex", ".ihex"))
    else:
        raise ValueError("Expected ELF, HEX, BIN or S19")


def read_image(path, address=None, device=None):
    regions = [(BASE, END)]
    if device:
        regions = []
        for bank in device["pflash"]:
            start = int(bank["base"], 0)
            if regions and regions[-1][1] == start:
                start = regions.pop()[0]
            regions.append((start, int(bank["base"], 0) + bank["size"]))
    capacity = sum(end - start for start, end in regions)
    pages = {}
    for addr, data in segments(Path(path), address, capacity):
        if 0x80000000 <= addr < 0x90000000:
            addr += 0x20000000
        if not any(lo <= addr and addr + len(data) <= hi for lo, hi in regions):
            raise ValueError(
                f"Outside {device['name'] if device else 'TC264'} PFlash: {addr:#x}"
            )
        data = memoryview(data)
        while data:
            offset = addr % PAGE
            size = min(PAGE - offset, len(data))
            block, mask = pages.setdefault(
                addr - offset, (bytearray(PAGE), bytearray(PAGE))
            )
            if any(mask[offset : offset + size]):
                raise ValueError(f"Overlapping image at {addr:#x}")
            block[offset : offset + size] = data[:size]
            mask[offset : offset + size] = b"\1" * size
            data = data[size:]
            addr += size
    if not pages:
        raise ValueError("Empty firmware")
    return pages


def check_boot(page):
    words = struct.unpack("<8I", page)
    crc = zlib.crc32(struct.pack(">6I", *words[:6]))
    if words[1] >> 16 != 0xB359 or words[6:] != (crc, crc ^ 0xFFFFFFFF):
        raise ValueError("Invalid TC2xx BMHD ID or CRC")


def ranges(addresses):
    spans = []
    for addr in sorted(addresses):
        if spans and addr == spans[-1][1]:
            spans[-1][1] += PAGE
        else:
            spans.append([addr, addr + PAGE])
    return [[hex(a), hex(b)] for a, b in spans]

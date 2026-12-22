"""TC26B PFlash transactions. An unreadable ECC page is never assumed erased."""

import json
import os
import re
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from .image import BASE, PAGE, check_boot, ranges, read_image

CHUNK = 1024


@dataclass(frozen=True)
class Sector:
    bank: int
    index: int
    start: int
    size: int

    @property
    def name(self):
        return f"PF{self.bank}:S{self.index}"

    def pages(self):
        return range(self.start, self.start + self.size, PAGE)


def geometry(device):
    for n, bank in enumerate(device["pflash"]):
        addr = int(bank["base"], 0)
        for i, size in enumerate(bank["logical"]):
            yield Sector(n, i, addr, size)
            addr += size


def nonblank(t, bank):
    t.call(f"flash probe {bank}")
    text = t.call(f"capture {{flash erase_check {bank}}}")
    used = set()
    for line in text.splitlines():
        if "#" in line:
            match = re.fullmatch(
                r"\s*#\s*(\d+): 0x[\da-fA-F]+ \(.*\) not erased\s*", line
            )
            if not match:
                raise RuntimeError(f"Unknown erase state: {line}")
            used.add(int(match[1]))
    if any(i >= t.device["pflash"][bank]["sectors"] for i in used):
        raise RuntimeError("Flash geometry mismatch")
    if "successfully checked erase state" not in text or bool(used) == (
        "Bank is erased" in text
    ):
        raise RuntimeError("Inconclusive hardware blank check")
    return used


def read_block(t, addr, size):
    return b"".join(x.to_bytes(4, "little") for x in t.words(addr, size // 4))


def read_pages(t, addr, size, data, gaps):
    try:
        block = read_block(t, addr, size)
    except RuntimeError:
        if size == PAGE:
            gaps.add(addr)
            return
        half = size // 2
        read_pages(t, addr, half, data, gaps)
        read_pages(t, addr + half, half, data, gaps)
        return
    for i in range(0, size, PAGE):
        data[addr + i] = block[i : i + PAGE]


def scan(t, sectors):
    occupied = {b: nonblank(t, b) for b in sorted({s.bank for s in sectors})}
    data, gaps = {}, set()
    for s in sectors:
        if s.index in occupied[s.bank]:
            for a in range(s.start, s.start + s.size, CHUNK):
                read_pages(t, a, CHUNK, data, gaps)
    return data, gaps


def backup(folder, device, sectors, old, gaps):
    folder.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(dir=folder, prefix="pflash-"))
    manifest = dict(
        chip=device["chip_id"],
        sectors=[s.name for s in sectors],
        data=ranges(old),
        gaps=ranges(gaps),
        blank=[s.name for s in sectors if s.start not in old and s.start not in gaps],
    )

    def record(addr, kind, block):
        raw = bytes([len(block)]) + addr.to_bytes(2, "big") + bytes([kind]) + block
        return ":" + raw.hex() + f"{-sum(raw) & 255:02x}\n"

    with (out / ("partial.hex" if gaps else "pflash.hex")).open("w") as stream:
        upper = None
        for a in sorted(old):
            if upper != a >> 16:
                upper = a >> 16
                stream.write(record(0, 4, upper.to_bytes(2, "big")))
            stream.write(record(a & 65535, 0, old[a]))
        stream.write(record(0, 1, b""))
        stream.flush()
        os.fsync(stream.fileno())
    (out / "map.json").write_text(json.dumps(manifest, indent=2) + "\n")
    if gaps:
        raise RuntimeError(f"Unreadable ECC pages, partial backup only: {out}")
    return str(out)


def merge(block, mask, previous):
    return bytes(a if valid else b for a, valid, b in zip(block, mask, previous))


def chunks(pages):
    # Never read across holes, which can contain unreadable ECC pages.
    for lo, hi in ranges(pages):
        stop = int(hi, 0)
        for start in range(int(lo, 0), stop, CHUNK):
            yield start, min(start + CHUNK, stop)


def verify(t, pages):
    for start, end in chunks(pages):
        data = read_block(t, start, end - start)
        for offset in range(0, end - start, PAGE):
            a = start + offset
            block, mask = pages[a]
            actual = data[offset : offset + PAGE]
            if merge(block, mask, actual) != actual:
                raise ValueError(f"Verify failed at page {a:#x}")


def program(t, s, pages, progress):
    # Use a fixed safe file name below a private temporary directory.
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="aurix-") as folder:
        file = Path(folder) / "chunk.bin"
        base = int(t.device["pflash"][s.bank]["base"], 0)
        for a, end in chunks(pages):
            chunk = {p: pages[p] for p in range(a, end, PAGE)}
            file.write_bytes(b"".join(chunk.values()))
            progress(f"{s.name} write {a:#x}..{end:#x}")
            t.check_stopped()
            t.call(f"flash write_bank {s.bank} {file} {a - base:#x}")
            verify(t, {p: (v, b"\1" * PAGE) for p, v in chunk.items()})


def transaction(t, device, op, args, progress=lambda msg: None):
    started = time.monotonic()
    image = (
        read_image(args["file"], args.get("address"))
        if op in ("flash", "verify")
        else {}
    )
    all_sectors = list(geometry(device))
    if op == "erase":
        sectors = [
            s
            for s in all_sectors
            if (f"PF{s.bank}", s.index) == (args["bank"], args["sector"])
        ]
        if not sectors or sectors[0].start == BASE:
            raise ValueError("Invalid sector or protected BMHD0 sector")
    elif op == "backup":
        sectors = all_sectors
    else:
        sectors = [s for s in all_sectors if any(a in image for a in s.pages())]
    if op == "flash":
        for raw in device["boot"]["bmhd"]:
            addr = int(raw, 0) | 0x20000000
            if addr in image:
                if not all(image[addr][1]):
                    raise ValueError("Partial BMHD update")
                if addr == BASE or image[addr][0][6:8] == b"\x59\xb3":
                    check_boot(image[addr][0])
    result = dict(
        device=device["name"],
        mode="live" if t else "offline",
        touched=[s.name for s in sectors],
        preserve=[s.name for s in all_sectors if s not in sectors],
        image_bytes=sum(sum(m) for _, m in image.values()),
        image_pages=ranges(image),
    )
    if not t:
        bursts = {a & ~255 for a in image}
        return dict(
            result,
            possible_erase=result["touched"],
            preserve_unlisted_bytes=True,
            blank_write_pages=ranges(
                a for b in bursts for a in range(b, b + 256, PAGE)
            ),
        )
    t.halt_all()
    if t.device != device:
        raise ValueError("Target changed")
    if op == "verify":
        verify(t, image)
        return dict(result, verified=True, seconds=time.monotonic() - started)
    progress("Checking sectors twice")
    old, gaps = scan(t, sectors)
    if (old, gaps) != scan(t, sectors):
        raise RuntimeError("Inconsistent PFlash reads")
    dry = args.get("dry_run", False)
    if not dry:
        result["backup"] = backup(Path(args["output"]), device, sectors, old, gaps)
        progress("Backup " + result["backup"])
    if gaps:
        raise ValueError(f"Cannot plan over unreadable pages: {ranges(gaps)}")
    if op == "backup":
        return dict(result, seconds=time.monotonic() - started)
    jobs = []
    for s in sectors:
        before = {a: old[a] for a in s.pages() if a in old}
        after = {} if op == "erase" else before.copy()
        for a in s.pages():
            if a in image:
                after[a] = merge(*image[a], before.get(a, bytes(PAGE)))
        # OpenOCD flash write_bank rounds both ends to 256-byte bursts.
        # Plan every padded page and verify it. Never program a burst twice.
        if not before:
            for burst in {a & ~255 for a in after}:
                for a in range(burst, burst + 256, PAGE):
                    after.setdefault(a, bytes(PAGE))
        if before == after:
            result["preserve"].append(s.name)
        else:
            jobs.append((s, bool(before), after))
    result.update(
        erase=[s.name for s, erase, _ in jobs if erase],
        write_pages=ranges(a for _, _, pages in jobs for a in pages),
    )
    if not dry:
        for s, erase, pages in sorted(jobs, key=lambda j: j[0].start == BASE):
            if erase:
                t.check_stopped()
                progress("Erase " + s.name)
                t.call(f"flash erase_sector {s.bank} {s.index} {s.index}")
                if s.index in nonblank(t, s.bank):
                    raise RuntimeError("Erase verification failed " + s.name)
            program(t, s, pages, progress)
        verify(t, image)
        result["verified"] = True
    return dict(result, seconds=round(time.monotonic() - started, 3))

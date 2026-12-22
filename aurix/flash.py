"""TC26B PFlash transactions. An unreadable ECC page is never assumed erased."""

import json
import os
import re
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from .image import BASE, PAGE, check_boot, ranges, read_image, segments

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


def reference_image(device, args):
    """Describe address coverage only. No TC26B BMHD, erase or write assumptions."""
    banks = device["pflash"]
    capacity = sum(b["size"] for b in banks)
    # Some derivatives have holes between banks (e.g. TC36x PF0 and PF1).
    regions = []
    for bank in banks:
        base = int(bank["base"], 0)
        if regions and regions[-1][1] == base:
            regions[-1][1] += bank["size"]
        else:
            regions.append([base, base + bank["size"]])
    spans = []
    for addr, data in segments(Path(args["file"]), args.get("address"), capacity):
        if 0x80000000 <= addr < 0x90000000:
            addr += 0x20000000
        if data:
            spans.append((addr, addr + len(data)))
    if not spans:
        raise ValueError("Empty firmware")
    merged = []
    for lo, hi in sorted(spans):
        if merged and lo < merged[-1][1]:
            raise ValueError(f"Overlapping image at {lo:#x}")
        if merged and lo == merged[-1][1]:
            merged[-1][1] = hi
        else:
            merged.append([lo, hi])
    for lo, hi in merged:
        if not any(start <= lo and hi <= end for start, end in regions):
            raise ValueError(
                f"Outside {device['name']} reference PFlash: [{lo:#x}, {hi:#x})"
            )
    touched, preserve = [], []
    cursor = 0
    for sector in geometry(device):
        while cursor < len(merged) and merged[cursor][1] <= sector.start:
            cursor += 1
        used = cursor < len(merged) and merged[cursor][0] < sector.start + sector.size
        (touched if used else preserve).append(
            f"{banks[sector.bank]['name']}:S{sector.index}"
        )
    return {
        "device": device["name"],
        "mode": "offline",
        "reference_only": True,
        "capacity_bytes": capacity,
        "image_bytes": sum(hi - lo for lo, hi in merged),
        "image_ranges": [[hex(lo), hex(hi)] for lo, hi in merged],
        "touched": touched,
        "preserve": preserve,
    }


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


def capacity(t):
    """Measure whole nonblank sectors, never infer used bytes from their contents."""
    t.halt_all()
    banks = []
    for i, bank in enumerate(t.device["pflash"]):
        t.check_stopped()
        occupied = sorted(nonblank(t, i))
        banks.append(
            dict(
                name=bank["name"],
                size=bank["size"],
                occupied=occupied,
                occupied_bytes=sum(bank["logical"][n] for n in occupied),
            )
        )
    return dict(device=t.device["name"], banks=banks)


class Progress:
    """Per-phase counters. Only count data after the operation succeeded."""

    def __init__(self, send, result):
        self.send = send
        self.info = {k: result[k] for k in ("device", "capacity_bytes", "image_bytes")}
        self.last = None
        self.sent_at = 0
        self.write_time = 0.0
        self.write_start = None

    def __call__(self, phase, done=0, total=0, detail=""):
        now = time.monotonic()
        if phase == self.last and 0 < done < total and now - self.sent_at < 0.08:
            return
        if phase == "write" and self.last != phase:
            self.write_start = now
        elif phase != "write" and self.write_start is not None:
            self.write_time += now - self.write_start
            self.write_start = None
        self.last, self.sent_at = phase, now
        event = dict(self.info, phase=phase, done=done, total=total, detail=detail)
        if phase == "write" and done:
            elapsed = self.write_time + (now - self.write_start)
            if elapsed > 0:
                event["bytes_per_second"] = round(done / elapsed)
        self.send(event)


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


def scan(t, sectors, report, phase):
    total = sum(s.size for s in sectors)
    done = 0
    report(phase, done, total)
    occupied = {b: nonblank(t, b) for b in sorted({s.bank for s in sectors})}
    data, gaps = {}, set()
    for s in sectors:
        if s.index in occupied[s.bank]:
            for a in range(s.start, s.start + s.size, CHUNK):
                read_pages(t, a, CHUNK, data, gaps)
                done += CHUNK
                report(phase, done, total, s.name)
        else:
            done += s.size
            report(phase, done, total, s.name)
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


def verify(t, pages, report=None):
    done, total = 0, len(pages) * PAGE
    if report:
        report("verify", done, total)
    for start, end in chunks(pages):
        data = read_block(t, start, end - start)
        for offset in range(0, end - start, PAGE):
            a = start + offset
            block, mask = pages[a]
            actual = data[offset : offset + PAGE]
            if merge(block, mask, actual) != actual:
                raise ValueError(f"Verify failed at page {a:#x}")
        if report:
            done += end - start
            report("verify", done, total, hex(start))


def program(t, s, pages, report, done, total):
    # Use a fixed safe file name below a private temporary directory.
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="aurix-") as folder:
        file = Path(folder) / "chunk.bin"
        base = int(t.device["pflash"][s.bank]["base"], 0)
        if pages:
            report("write", done, total, s.name)
        for a, end in chunks(pages):
            chunk = {p: pages[p] for p in range(a, end, PAGE)}
            file.write_bytes(b"".join(chunk.values()))
            t.check_stopped()
            t.call(f"flash write_bank {s.bank} {file} {a - base:#x}")
            verify(t, {p: (v, b"\1" * PAGE) for p, v in chunk.items()})
            done += end - a
            report("write", done, total, f"{s.name} {a:#x}")
    return done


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
        capacity_bytes=sum(s.size for s in all_sectors),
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
    report = Progress(progress, result)
    report("halt")
    t.halt_all()
    if t.device != device:
        raise ValueError("Target changed")
    if op == "verify":
        verify(t, image, report)
        return dict(result, verified=True, seconds=time.monotonic() - started)
    old, gaps = scan(t, sectors, report, "scan")
    if (old, gaps) != scan(t, sectors, report, "rescan"):
        raise RuntimeError("Inconsistent PFlash reads")
    dry = args.get("dry_run", False)
    if not dry:
        report("backup")
        result["backup"] = backup(Path(args["output"]), device, sectors, old, gaps)
        report("backup", detail=result["backup"])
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
        write_bytes=sum(len(pages) * PAGE for _, _, pages in jobs),
        write_pages=ranges(a for _, _, pages in jobs for a in pages),
    )
    if not dry:
        done = 0
        for s, erase, pages in sorted(jobs, key=lambda j: j[0].start == BASE):
            if erase:
                t.check_stopped()
                report("erase", detail=s.name)
                t.call(f"flash erase_sector {s.bank} {s.index} {s.index}")
                if s.index in nonblank(t, s.bank):
                    raise RuntimeError("Erase verification failed " + s.name)
            done = program(t, s, pages, report, done, result["write_bytes"])
        if image:
            verify(t, image, report)
        result["verified"] = True
    return dict(result, seconds=round(time.monotonic() - started, 3))

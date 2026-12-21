"""Regenerate the shared TC26B geometry from the pinned Infineon checkout."""

import json
import re
from pathlib import Path

root = Path(__file__).resolve().parents[1]
base = root / "build/illd/src/TC26B/BaseSw"
src = (base / "iLLD/TC26B/Tricore/_Impl/IfxFlash_cfg.c").read_text()
scu = (base / "Infra/Sfr/TC26B/_Reg/IfxScu_reg.h").read_text()
link = next(
    (root / "build/illd/examples/BaseFramework_TC26B").rglob(
        "Config_Tricore_Gnuc/*.lsl"
    )
).read_text()
banks = []
for n in range(2):
    bank = dict(name=f"PF{n}")
    for kind, prefix in [("logical", "S"), ("physical", "PS")]:
        pairs = re.findall(r"\{(0x\w+), (0x\w+)\},\s*// PF%d %s\d+" % (n, prefix), src)
        pos = int(pairs[0][0], 16)
        assert bank.setdefault("base", hex(pos)) == hex(pos)
        bank[kind] = []
        for start, end in pairs:
            assert pos == int(start, 16)
            size = int(end, 16) + 1 - pos
            bank[kind].append(size)
            pos += size
        assert bank.setdefault("size", sum(bank[kind])) == sum(bank[kind])
    bank["sectors"] = len(bank["logical"])
    banks.append(bank)
assert [b["sectors"] for b in banks] == [23, 25]
ram = {
    k: dict(base=a, size=int(s) * 1024)
    for k, a, s in re.findall(
        r"(dsram[01]|psram[01]|lmuram) \(.*?\): org = (0x\w+), len = (\d+)K", link
    )
}
wdt = dict(re.findall(r"#define SCU_(WDT\w+_CON0) .*?\)(0x[0-9A-F]+)u", scu))
assert len(ram) == 5 and len(wdt) == 3
out = root / "devices/tc2xx/tc26b.yaml"
out.write_text(json.dumps(dict(pflash=banks, ram=ram, watchdog=wdt), indent=2) + "\n")

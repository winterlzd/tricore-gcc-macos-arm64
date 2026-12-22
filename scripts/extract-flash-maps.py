"""Extract offline family reference maps. Never enable hardware via this script."""

import json
import re
from itertools import groupby
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[1]
revision = "0ac35954997fc5045f25f477c29c169bd4dd23da"
families = {
    "TC22x": "TC22A",
    "TC23x": "TC23A",
    "TC277": "TC27D",
    "TC297": "TC29B",
    "TC364": "TC36x",
    "TC375": "TC37x",
    "TC387": "TC38x",
    "TC397": "TC39xB",
}
verified_boards = {"TC387": "Longqiu TC387QP"}


def fetch(url):
    with TemporaryDirectory() as folder:
        dest = Path(folder) / "source"
        run(
            [
                "curl",
                "-fsSL",
                "--retry",
                "3",
                "--retry-all-errors",
                "--max-time",
                "25",
                "-o",
                dest,
                url,
            ],
            check=True,
        )
        return dest.read_text()


def extract(text):
    banks = {}
    for name, field in [("Log", "logical"), ("Phys", "physical")]:
        table = text.split("IfxFlash_pFlashTable" + name + "[")[1].split("};")[0]
        rows = re.findall(r"\{(0x\w+),\s*(0x\w+)\}.*?(PF\d+)", table)
        if not rows or len(rows) != table.count("{") - 1:
            raise ValueError(f"Incomplete {name} table")
        for num, group in groupby(rows, key=lambda r: r[2]):
            items = list(group)
            start = pos = int(items[0][0], 16)
            sizes = []
            for a, b, _ in items:
                if int(a, 16) != pos:
                    raise ValueError(f"Discontinuous {num} at {a}")
                pos = int(b, 16) + 1
                sizes.append(pos - int(a, 16))
            bank = banks.setdefault(
                num, dict(name=num, base=hex(start), size=pos - start)
            )
            if (
                field in bank
                or bank["base"] != hex(start)
                or bank["size"] != pos - start
            ):
                raise ValueError("Bank mismatch")
            bank[field + "_runs"] = [[len(list(g)), v] for v, g in groupby(sizes)]
            if name == "Log":
                bank["sectors"] = len(items)
    return list(banks.values())


for model, family in families.items():
    if family.startswith("TC2"):
        source = f"src/{family}/BaseSw/iLLD/{family}/Tricore/_Impl/IfxFlash_cfg.c"
        src = (root / "build/illd" / source).read_text()
    else:
        source = f"https://raw.githubusercontent.com/Infineon/illd_release_tc3x/{revision}/src/BaseSw/iLLD/TC3xx/Tricore/_Impl/{family}/IfxFlash_cfg_{family}.c"
        src = fetch(source)
    data = dict(
        name=model,
        family=family,
        reference_only=True,
        verified=verified_boards.get(model, False),
        source=source,
        pflash=extract(src),
    )
    out = root / "devices" / (model[:3].lower() + "xx") / (model.lower() + ".yaml")
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(data, indent=2) + "\n")
    print(model, [b["sectors"] for b in data["pflash"]])

source = "https://raw.githubusercontent.com/Infineon/illd_release_tc4x/b5996df6bd1cf471040cb18a1c40191a0123cab3/src/Libraries/iLLD/TC4xx/Tricore/_Impl/"
header = fetch(source + "TC4Dx/IfxFlash_cfg_TC4Dx.h")
tables = fetch(source + "IfxFlash_cfg.c")
banks = []
pos = 0xA0000000
for name, raw in re.findall(
    r"#define IFXFLASH_PFLASH_(P\d\d)_SIZE\s+\((0x\w+)\)", header
):
    size = int(raw, 16)
    banks.append(
        dict(
            name=name,
            base=hex(pos),
            size=size,
            sectors=size // 16384,
            logical_runs=[[size // 16384, 16384]],
            physical_runs=[[size // 524288, 524288]],
        )
    )
    pos += size
assert len(banks) == 12 and pos == 0xA1400000
for kind, step in [("Log", 16384), ("Phys", 524288)]:
    table = tables.split("IfxFlash_pFlashTable" + kind + "[")[1].split("};")[0]
    pairs = re.findall(r"\{(0x\w+),\s*(0x\w+)\}", table)
    assert [(int(a, 16), int(b, 16)) for a, b in pairs] == [
        (a, a + step - 1) for a in range(0xA0000000, pos, step)
    ]
out = root / "devices/tc4xx/tc4dx.yaml"
out.parent.mkdir(exist_ok=True)
out.write_text(
    json.dumps(
        dict(
            name="TC4Dx",
            family="TC4Dx",
            reference_only=True,
            verified=False,
            source=source,
            pflash=banks,
        ),
        indent=2,
    )
    + "\n"
)

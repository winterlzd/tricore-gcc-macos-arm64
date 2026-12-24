"""Cross-build board examples and inspect the resulting ELF without USB access."""

import argparse
import concurrent.futures
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from aurix import core  # noqa: E402


def check(pair):
    board, example = pair
    with tempfile.TemporaryDirectory(prefix=f"{board}-{example}-") as folder:
        project = Path(folder) / "project"
        core.new(project, board, example=example)
        reports = []
        for args in (["build"], ["flash", "--dry-run"], ["flash", "build/firmware.hex", "--dry-run"]):
            result = subprocess.run(
                [ROOT / "bin/aurix", "--json", *args], cwd=project,
                env=dict(os.environ, CMAKE_BUILD_PARALLEL_LEVEL="4"),
                capture_output=True, text=True,
            )
            if result.returncode:
                print(board, example, result.stdout, result.stderr, flush=True)
                return False
            if args[0] == "flash":
                report = json.loads(result.stdout)
                reports.append((report["image_bytes"], report["touched"]))
        elf = project / "build/firmware.elf"
        symbols = core.command([core.PREFIX + "nm", elf])
        entry = "80000020" if core.BOARDS[board]["device"].startswith("TC2") else "80000000"
        if (reports[0] != reports[1] or not reports[0][0] or f"{entry} T _start" not in symbols
                or "80002000 T interrupts" not in symbols or "80004000 T traps" not in symbols
                or (" T start1" in symbols) != (example == "multicore")):
            print(board, example, "invalid image or vector layout", reports, flush=True)
            return False
        print(board, example, "OK", flush=True)
        return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boards", nargs="+", choices=core.BOARDS, default=list(core.BOARDS))
    parser.add_argument("--examples", nargs="+", choices=core.EXAMPLES, default=core.EXAMPLES)
    args = parser.parse_args()
    pairs = [(b, e) for b in args.boards for e in args.examples if e in core.examples(core.BOARDS[b])]
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(check, pairs))
    print(f"{sum(results)}/{len(results)} passed")
    sys.exit(not all(results))

#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ARCHIVE="$ROOT/sources/tricore-toolchain-source.tar.gz"
TARGET_DIR="$ROOT/.toolchain-src/tricore-gcc-toolchain"

if [[ -d "$TARGET_DIR/tricore-gcc" && -d "$TARGET_DIR/tricore-binutils-gdb" && -d "$TARGET_DIR/tricore-newlib-cygwin" ]]; then
    echo 'Source directory already exists; leaving it unchanged.'
elif [[ -f "$ARCHIVE" ]]; then
    python3 - "$ROOT" <<'PY'
from pathlib import Path
import hashlib
import sys
root = Path(sys.argv[1])
name = 'tricore-toolchain-source.tar.gz'
entries = dict(line.split(None, 1)[::-1] for line in
               (root/'sources/SHA256SUMS.txt').read_text().splitlines() if line.strip())
path = root/'sources'/name
digest = hashlib.sha256()
with path.open('rb') as stream:
    for block in iter(lambda: stream.read(1024*1024), b''):
        digest.update(block)
if entries.get(name) != digest.hexdigest():
    raise SystemExit('Toolchain source SHA-256 verification failed')
PY
    mkdir -p "$ROOT/.toolchain-src"
    tar -xzf "$ARCHIVE" -C "$ROOT/.toolchain-src"
else
    echo "Local source archive not found; fetching pinned commits from sources.lock.json..."
    mkdir -p "$TARGET_DIR"
    python3 - "$ROOT" "$TARGET_DIR" <<'PY'
from pathlib import Path
import json
import subprocess
import sys

root = Path(sys.argv[1])
target_dir = Path(sys.argv[2])
lock = json.loads((root / 'sources.lock.json').read_text())

for comp in lock['components']:
    name = comp['name']
    url = comp['url']
    commit = comp['commit']
    dest = target_dir / name
    if dest.exists():
        print(f'Component {name} already exists; skipping.')
        continue
    print(f'Fetching {name} @ {commit} from {url}')
    dest.mkdir(parents=True, exist_ok=True)
    subprocess.run(['git', 'init', '-q'], cwd=dest, check=True)
    subprocess.run(['git', 'remote', 'add', 'origin', url], cwd=dest, check=True)
    try:
        subprocess.run(['git', 'fetch', '--depth', '1', 'origin', commit], cwd=dest, check=True)
    except subprocess.CalledProcessError:
        subprocess.run(['git', 'fetch', 'origin'], cwd=dest, check=True)
    subprocess.run(['git', 'checkout', '--detach', commit], cwd=dest, check=True)
PY
fi

bash "$ROOT/scripts/apply-toolchain-patches.sh"

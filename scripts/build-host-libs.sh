#!/bin/bash
# Build for the deployment target instead of using host-specific Homebrew bottles.
set -euo pipefail
cd "$(dirname "$0")/.."
export MACOSX_DEPLOYMENT_TARGET=${MACOSX_DEPLOYMENT_TARGET:-13.0}
export CC=clang CXX=clang++ CFLAGS='-O2 -std=gnu11' CXXFLAGS='-O2 -std=gnu++17'
export LDFLAGS='-Wl,-headerpad_max_install_names'
export PATH="$(brew --prefix texinfo)/bin:$PATH"
prefix="$PWD/.toolchain-build/host"
mkdir -p "$prefix" sources
python3 - <<'PY'
from pathlib import Path
import hashlib, json, subprocess
lock = json.loads(Path('sources.lock.json').read_text())
for package in [*lock['host_libraries'], lock['usb_library']]:
    file = Path('sources') / package['archive']
    def valid():
        return file.is_file() and hashlib.sha256(file.read_bytes()).hexdigest() == package['sha256']
    url = package['url']
    for mirror in dict.fromkeys([url.replace('ftpmirror.gnu.org/gnu', 'ftp.gnu.org/gnu'), url, *package.get('mirrors', [])]):
        if valid():
            break
        subprocess.run(['curl','-qfsSL','--proto','=https','--retry','2','-o',file,mirror])
    if not valid():
        raise SystemExit(f'Invalid source archive: {file}')
    target = Path('.toolchain-build') / package['name']
    if not (target / 'configure').exists():
        target.mkdir(exist_ok=True)
        subprocess.run(['tar','-xf',file,'--strip-components=1','-C',target],check=True)
PY
build_library() (
    local name=$1
    shift
    cd ".toolchain-build/$name"
    if [[ -f installed ]]; then exit; fi
    ./configure --prefix="$prefix" --disable-static --enable-shared "$@"
    gmake -j"${JOBS:-4}" MAKEINFO=true
    gmake install MAKEINFO=true
    touch installed
)
build_library libusb --disable-examples --disable-tests-build
build_library gmp --disable-assembly
build_library mpfr --with-gmp="$prefix"
build_library libmpc --with-gmp="$prefix" --with-mpfr="$prefix"
build_library isl --with-gmp-prefix="$prefix" --disable-isl-cpp

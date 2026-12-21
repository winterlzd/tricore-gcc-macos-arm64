#!/usr/bin/env bash
# Run from a checkout or pipe this script to bash.
set -euo pipefail

python3 -I -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else "aurix requires Python 3.9+")'

root=/dev/null
if [[ -n ${BASH_SOURCE[0]:-} && -f ${BASH_SOURCE[0]:-} ]]; then
    root=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
fi
if [[ ! -f $root/aurix/install.py ]]; then
    root=$(mktemp -d "${TMPDIR:-/tmp}/aurix-install.XXXXXXXX")
    trap 'rm -rf "$root"' EXIT
    curl -q -fsSL --retry 2 --proto '=https' \
        https://codeload.github.com/winterlzd/tricore-gcc-macos-arm64/tar.gz/refs/heads/main \
        -o "$root/source.tar.gz"
    tar -xzf "$root/source.tar.gz" -C "$root" --strip-components=1
fi
python3 -I "$root/aurix/install.py"

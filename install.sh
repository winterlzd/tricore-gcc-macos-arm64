#!/usr/bin/env bash
# Run from a checkout or pipe this script to bash.
set -euo pipefail

install_progress() {
    local percent=$1 label=$2 filled=$(( $1 / 5 ))
    local full='####################' empty='--------------------'
    if [[ -t 2 && ${TERM:-} != dumb ]]; then
        printf '\rInstalling aurix  [%s%s] %3d%%  %-22s' "${full:0:filled}" "${empty:filled}" "$percent" "$label" >&2
    else
        printf 'Installing aurix  [%s%s] %3d%%  %s\n' "${full:0:filled}" "${empty:filled}" "$percent" "$label" >&2
    fi
}

install_progress 0 'Checking Python'
python3 -I -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else "aurix requires Python 3.9+")'

root=/dev/null
if [[ -n ${BASH_SOURCE[0]:-} && -f ${BASH_SOURCE[0]:-} ]]; then
    root=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
fi
if [[ ! -f $root/aurix/install.py ]]; then
    root=$(mktemp -d "${TMPDIR:-/tmp}/aurix-install.XXXXXXXX")
    trap 'rm -rf "$root"' EXIT
    install_progress 10 'Downloading CLI'
    meter=(-sS)
    if [[ -t 2 && ${TERM:-} != dumb ]]; then
        printf '\n' >&2
        meter=(--progress-bar)
    fi
    curl -q -fL "${meter[@]}" --retry 2 --proto '=https' \
        https://codeload.github.com/winterlzd/tricore-gcc-macos-arm64/tar.gz/refs/heads/main \
        -o "$root/source.tar.gz"
    install_progress 55 'Extracting CLI'
    tar -xzf "$root/source.tar.gz" -C "$root" --strip-components=1
fi
install_progress 70 'Installing and testing'
message=$(python3 -I "$root/aurix/install.py")
install_progress 100 'Ready'
if [[ -t 2 && ${TERM:-} != dumb ]]; then printf '\n' >&2; fi
printf '%s\n' "$message"

#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export COPYFILE_DISABLE=1
out="$PWD/dist/release"
version=${1:?Usage: package-clients.sh v1.1.0}
[[ $version =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]
[[ $(/usr/libexec/PlistBuddy -c 'Print CFBundleShortVersionString' desktop/Resources/Info.plist) == "${version#v}" ]]
digest=$(shasum -a 256 "$out/aurix-sdk-macos-arm64.tar.gz" | awk '{print $1}')
cat >aurix/sdk.py <<EOF
"""Pinned SDK shared by the standalone CLI and the TricoreKit backend."""

SDK_VERSION = "$version"
SDK_SHA = "$digest"
EOF
cp aurix/sdk.py "$out/sdk.py"
./desktop/build-app.sh
cp desktop/dist/TricoreKit-macos-arm64.zip "$out/"
stage=$(mktemp -d "$PWD/desktop/.build/cli.XXXXXXXX")
trap 'rm -rf "$stage"' EXIT
mkdir "$stage/aurix-cli"
cp -R desktop/dist/TricoreKit.app/Contents/Resources/Backend/. "$stage/aurix-cli/"
cp install.sh "$stage/aurix-cli/"
tar -C "$stage" -czf "$out/aurix-cli.tar.gz" aurix-cli
cd "$out"
shasum -a 256 *.tar.* *.zip *.json *.py LICENSE THIRD_PARTY_NOTICES.md >SHA256SUMS

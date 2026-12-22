#!/bin/bash
set -euo pipefail
desktop=$(cd "$(dirname "$0")" && pwd)
root=$(dirname "$desktop")
# Some CLT SwiftPM versions use the deployment target as the linked SDK,
# which makes AppKit fall back to the pre-Liquid Glass compatibility UI.
sdk_name=${TRICOREKIT_SDK:-macosx}
sdk=$(xcrun --sdk "$sdk_name" --show-sdk-version)
sdk_path=$(xcrun --sdk "$sdk_name" --show-sdk-path)
swift build --package-path "$desktop" --sdk "$sdk_path" -c release \
    -Xlinker -platform_version -Xlinker macos -Xlinker 26.0 -Xlinker "$sdk"
bin=$(swift build --package-path "$desktop" --sdk "$sdk_path" -c release --show-bin-path)
mkdir -p "$desktop/dist"
stage=$(mktemp -d "$desktop/.build/app.XXXXXXXX")
trap 'rm -rf "$stage"' EXIT
app="$stage/TricoreKit.app"
resources="$app/Contents/Resources"
backend="$resources/Backend"
mkdir -p "$app/Contents/MacOS" "$backend/bin" "$backend/aurix" "$stage/AppIcon.iconset"
cp "$bin/TricoreKit" "$app/Contents/MacOS/"
otool -l "$app/Contents/MacOS/TricoreKit" | awk '$1 == "sdk" && $2 >= 26 { sdk = 1 } $1 == "minos" && $2 == 26 { min = 1 } END { exit !(sdk && min) }'
cp "$desktop/Resources/Info.plist" "$app/Contents/"
swift "$desktop/Resources/Icon.swift" "$stage/AppIcon.iconset"
iconutil --convert icns "$stage/AppIcon.iconset" --output "$resources/TricoreKit.icns"
cp "$root/bin/aurix" "$backend/bin/"
cp "$root/aurix/"*.py "$backend/aurix/"
cp "$root/LICENSE" "$root/THIRD_PARTY_NOTICES.md" "$backend/"
for folder in adapters boards devices templates cmake; do
    cp -R "$root/$folder" "$backend/"
done
PYTHONDONTWRITEBYTECODE=1 "$backend/bin/aurix" --help >/dev/null
codesign --force --sign - "$app"
codesign --verify --strict "$app"
if [[ -d "$desktop/dist/TricoreKit.app" ]]; then
    mv "$desktop/dist/TricoreKit.app" "$stage/previous.app"
fi
mv "$app" "$desktop/dist/"
ditto -c -k --keepParent "$desktop/dist/TricoreKit.app" "$desktop/dist/TricoreKit-macos-arm64.zip"
echo "$desktop/dist/TricoreKit.app"

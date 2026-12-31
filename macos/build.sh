#!/bin/bash
# Build from a clean working directory with uv and the Apple command line tools.
set -euo pipefail
cd "$(dirname "$0")/.."
test "$(uname -m)" = arm64
mkdir -p work/licenses
stage=$(mktemp -d "$PWD/work/beta.XXXXXX")
app="$stage/Vltava Translate.app"
zip="$stage/Vltava-Translate-1.6.0-arm64.zip"
fetch() {
    local url="$1" path="$2" digest="$3"
    if ! test -f "$path"; then
        curl --fail --location --silent --show-error --retry 3 "$url" -o "$stage/download"
        echo "$digest  $stage/download" | shasum -a 256 -c -
        mv "$stage/download" "$path"
    fi
    echo "$digest  $path" | shasum -a 256 -c -
}
fetch 'https://github.com/astral-sh/python-build-standalone/releases/download/20261026/cpython-3.13.18%2B20261026-aarch64-apple-darwin-pgo%2Blto-full.tar.zst' work/python.tar.zst 5706f1fdf82f7ea10b56a9b9cbadfa5f372010568a9794f19e0af4c48d975f34
fetch https://raw.githubusercontent.com/OpenNMT/CTranslate2/v4.9.5/LICENSE work/licenses/CTranslate2.txt 54aa79d9fe3c09e67a16dcd95b9e88676405a6ec174efda31036983cf7672ecb
fetch https://raw.githubusercontent.com/google/sentencepiece/v0.2.3/LICENSE work/licenses/SentencePiece.txt cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30
tar -xf work/python.tar.zst -C "$stage" python/licenses python/install/bin/python3.13 python/install/lib/python3.13
uv run --frozen python macos/package.py "$app"
mkdir -p "$app/Contents/MacOS" "$stage/Vltava.iconset"
swiftc -swift-version 5 -target arm64-apple-macos14.0 -O macos/Vltava.swift macos/Keychain.swift macos/Login.swift macos/Updates.swift macos/Delta.swift macos/ScriptRefresh.swift -o "$app/Contents/MacOS/Vltava"
swift macos/Icon.swift "$stage/Vltava.iconset"
iconutil -c icns "$stage/Vltava.iconset" -o "$app/Contents/Resources/Vltava.icns"
find "$app/Contents/Resources/Runtime" -type f \( -name '*.dylib' -o -name '*.so' -o -name python3.13 \) -exec codesign --force --sign - --timestamp=none '{}' \;
codesign --force --sign - --timestamp=none "$app"
codesign --verify --deep --strict --verbose=2 "$app"
ditto -c -k --norsrc --keepParent "$app" "$zip"
uv run --frozen python macos/delta.py "$zip" work
echo "$zip"

#!/bin/bash
# dist/MacPad.app'ten sürükle-bırak kurulumlu MacPad.dmg üretir.
set -euo pipefail
cd "$(dirname "$0")"
APP=dist/MacPad.app
[ -d "$APP" ] || { echo "Önce ./build_app.sh çalıştırın"; exit 1; }
VER=$(/usr/libexec/PlistBuddy -c "Print CFBundleShortVersionString" "$APP/Contents/Info.plist")
OUT="dist/MacPad-$VER-$(uname -m).dmg"
STAGE=$(mktemp -d)
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
rm -f "$OUT"
hdiutil create -volname "MacPad $VER" -srcfolder "$STAGE" -ov -format UDZO -fs HFS+ "$OUT" >/dev/null
rm -rf "$STAGE"
hdiutil verify "$OUT" >/dev/null && echo "✅ $OUT  ($(du -h "$OUT" | cut -f1))"

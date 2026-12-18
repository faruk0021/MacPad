#!/bin/bash
# dist/MacPad.app'ten sürükle-bırak kurulumlu DMG üretir.
# İsteğe bağlı:  SIGN_IDENTITY="Developer ID Application: Ad Soyad (TEAMID)"
#                APPLE_ID, APPLE_TEAM_ID, APPLE_APP_PASSWORD  -> Apple onayı (notarization)
set -euo pipefail
cd "$(dirname "$0")"
APP=dist/MacPad.app
[ -d "$APP" ] || { echo "Önce ./build_app.sh çalıştırın"; exit 1; }
VER=$(/usr/libexec/PlistBuddy -c "Print CFBundleShortVersionString" "$APP/Contents/Info.plist")
OUT="dist/MacPad-$VER-$(uname -m).dmg"

notarize() {  # $1 = dosya
  xcrun notarytool submit "$1" --apple-id "$APPLE_ID" --team-id "$APPLE_TEAM_ID" \
        --password "$APPLE_APP_PASSWORD" --wait --timeout 30m
}

if [ -n "${SIGN_IDENTITY:-}" ] && [ -n "${APPLE_ID:-}" ]; then
  echo "==> Uygulama Apple onayına gönderiliyor"
  ditto -c -k --keepParent "$APP" dist/MacPad-notarize.zip
  notarize dist/MacPad-notarize.zip
  xcrun stapler staple "$APP"
  rm -f dist/MacPad-notarize.zip
fi

STAGE=$(mktemp -d)
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
rm -f "$OUT"
hdiutil create -volname "MacPad $VER" -srcfolder "$STAGE" -ov -format UDZO -fs HFS+ "$OUT" >/dev/null
rm -rf "$STAGE"

if [ -n "${SIGN_IDENTITY:-}" ]; then
  codesign --force --timestamp --sign "$SIGN_IDENTITY" "$OUT"
  if [ -n "${APPLE_ID:-}" ]; then
    echo "==> DMG Apple onayına gönderiliyor"
    notarize "$OUT"
    xcrun stapler staple "$OUT"
    spctl --assess --type open --context context:primary-signature -v "$OUT" && echo "    Gatekeeper: kabul edildi"
  fi
fi
hdiutil verify "$OUT" >/dev/null && echo "✅ $OUT  ($(du -h "$OUT" | cut -f1))"

#!/bin/bash
# MacPad.app paketini oluşturur.  Kullanım:  ./build_app.sh
set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"
"$PY" - <<'PYEOF'
import sys
if sys.version_info < (3, 9):
    sys.exit(f"Python 3.9+ gerekli, bulunan: {sys.version.split()[0]}  (brew install python)")
PYEOF

echo "==> Sanal ortam hazırlanıyor (.venv)"
if [ ! -x .venv/bin/python ]; then
  "$PY" -m venv .venv
fi
.venv/bin/python -m pip install --upgrade pip >/dev/null
.venv/bin/python -m pip install -r requirements.txt "pyinstaller>=6.3"

echo "==> Simge (icon.icns) üretiliyor"
if [ ! -f assets/icon.icns ]; then
  ICONSET=assets/icon.iconset
  rm -rf "$ICONSET" && mkdir -p "$ICONSET"
  for s in 16 32 128 256 512; do
    sips -z $s $s assets/icon.png --out "$ICONSET/icon_${s}x${s}.png" >/dev/null
    d=$((s*2))
    sips -z $d $d assets/icon.png --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
  done
  iconutil -c icns "$ICONSET" -o assets/icon.icns
  rm -rf "$ICONSET"
fi

echo "==> Paketleniyor (PyInstaller)"
rm -rf build dist
.venv/bin/pyinstaller --noconfirm --clean MacPad.spec

APP=dist/MacPad.app
xattr -cr "$APP" 2>/dev/null || true
if [ -n "${SIGN_IDENTITY:-}" ]; then
  # Apple Developer ID ile imza + Hardened Runtime (notarization için zorunlu)
  echo "==> Developer ID ile imzalanıyor: $SIGN_IDENTITY"
  codesign --force --deep --timestamp --options runtime \
           --entitlements entitlements.plist --sign "$SIGN_IDENTITY" "$APP"
else
  echo "==> Yerel (ad-hoc) imza — yayıncı adı görünmez (SIGN_IDENTITY tanımlı değil)"
  codesign --force --deep --sign - "$APP"
fi
codesign --verify --deep --strict "$APP" && echo "    imza doğrulandı"
codesign -dv "$APP" 2>&1 | grep -E "Authority=|TeamIdentifier=|Signature=" | sed 's/^/    /' || true

echo "==> Açılış testi"
rm -f "$HOME/Library/Logs/MacPad/macpad.log"
MACPAD_SELFTEST=1 MACPAD_SELFTEST_MS=4000 "$APP/Contents/MacOS/MacPad" || true
if grep -q "SELFTEST OK" "$HOME/Library/Logs/MacPad/macpad.log" 2>/dev/null; then
  echo "    ✅ uygulama açıldı ve kapandı"
else
  echo "    ❌ uygulama açılamadı — günlük:"
  cat "$HOME/Library/Logs/MacPad/macpad.log" 2>/dev/null || true
  exit 1
fi

echo ""
echo "✅ Hazır:  $APP"
echo "   DMG için:  ./make_dmg.sh"

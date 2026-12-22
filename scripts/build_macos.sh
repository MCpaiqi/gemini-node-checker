#!/bin/sh
set -eu

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT_DIR"
if [ -n "${PYTHON:-}" ]; then
    BUILD_PYTHON=$PYTHON
else
    BUILD_PYTHON=
    for candidate in python3.12 python3; do
        if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import PyInstaller' >/dev/null 2>&1; then
            BUILD_PYTHON=$candidate
            break
        fi
    done
    if [ -z "$BUILD_PYTHON" ]; then
        printf '%s\n' '找不到带 PyInstaller 的 Python。请先安装依赖，或设置 PYTHON=/path/to/python。' >&2
        exit 1
    fi
fi
ARCH=$(uname -m)
OUT_DIR=${OUT_DIR:-release}

"$BUILD_PYTHON" - <<'PY'
from pathlib import Path
import shutil

for name in ("build", "release"):
    path = Path(name)
    if path.exists():
        shutil.rmtree(path)
    path.mkdir()
PY

"$BUILD_PYTHON" -m PyInstaller \
  --noconfirm --clean --windowed \
  --name GeminiNodeChecker \
  --icon "$ROOT_DIR/assets/icon.icns" \
  --add-data "$ROOT_DIR/assets/icon.png:assets" \
  --osx-bundle-identifier com.mcpaiqi.geminodechecker \
  --distpath "$OUT_DIR" \
  --workpath build/pyinstaller \
  --specpath build \
  run_gui.pyw

ZIP_PATH="$OUT_DIR/GeminiNodeChecker-macos-$ARCH.zip"
ditto -c -k --sequesterRsrc --keepParent "$OUT_DIR/GeminiNodeChecker.app" "$ZIP_PATH"
shasum -a 256 "$ZIP_PATH" > "$ZIP_PATH.sha256"

DMG_PATH="$OUT_DIR/GeminiNodeChecker-macos-$ARCH.dmg"
DMG_STAGING=$(mktemp -d "${TMPDIR:-/tmp}/gemini-node-checker-dmg.XXXXXX")
cleanup_dmg_staging() {
    "$BUILD_PYTHON" - "$DMG_STAGING" <<'PY'
from pathlib import Path
import shutil
import sys

path = Path(sys.argv[1])
if path.exists():
    shutil.rmtree(path)
PY
}
trap cleanup_dmg_staging EXIT
cp -R "$OUT_DIR/GeminiNodeChecker.app" "$DMG_STAGING/"
ln -s /Applications "$DMG_STAGING/Applications"
hdiutil create \
  -volname "Gemini Node Checker" \
  -srcfolder "$DMG_STAGING" \
  -ov \
  -format UDZO \
  -imagekey zlib-level=9 \
  "$DMG_PATH" >/dev/null
shasum -a 256 "$DMG_PATH" > "$DMG_PATH.sha256"

printf '%s\n' "Created $ZIP_PATH" "Created $DMG_PATH"
cat "$ZIP_PATH.sha256" "$DMG_PATH.sha256"

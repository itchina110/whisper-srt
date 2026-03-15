#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"

PY_BIN="${PY_BIN:-python3.11}"
if ! command -v "$PY_BIN" >/dev/null 2>&1; then
  PY_BIN="python3"
fi

"$PY_BIN" -m venv "$ROOT_DIR/.venv"
source "$ROOT_DIR/.venv/bin/activate"

pip install -r "$ROOT_DIR/requirements.txt"
pip install pyinstaller

ICON_ARG=""
if [ -f "$ROOT_DIR/assets/icon.icns" ]; then
  ICON_ARG="--icon $ROOT_DIR/assets/icon.icns"
else
  if [ -f "$ROOT_DIR/assets/icon.svg" ] && [ ! -f "$ROOT_DIR/assets/icon.png" ]; then
    "$PY_BIN" - <<'PY'
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
import os

root = os.path.dirname(__file__)
svg_path = os.path.join(root, "assets", "icon.svg")
png_path = os.path.join(root, "assets", "icon.png")
renderer = QSvgRenderer(svg_path)
if renderer.isValid():
    image = QImage(1024, 1024, QImage.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    renderer.render(painter)
    painter.end()
    image.save(png_path)
PY
  fi
fi

if [ -f "$ROOT_DIR/assets/icon.png" ] && [ ! -f "$ROOT_DIR/assets/icon.icns" ]; then
  ICONSET_DIR="$ROOT_DIR/assets/WhisperSRT.iconset"
  rm -rf "$ICONSET_DIR"
  mkdir -p "$ICONSET_DIR"
  sips -z 16 16     "$ROOT_DIR/assets/icon.png" --out "$ICONSET_DIR/icon_16x16.png" >/dev/null
  sips -z 32 32     "$ROOT_DIR/assets/icon.png" --out "$ICONSET_DIR/icon_16x16@2x.png" >/dev/null
  sips -z 32 32     "$ROOT_DIR/assets/icon.png" --out "$ICONSET_DIR/icon_32x32.png" >/dev/null
  sips -z 64 64     "$ROOT_DIR/assets/icon.png" --out "$ICONSET_DIR/icon_32x32@2x.png" >/dev/null
  sips -z 128 128   "$ROOT_DIR/assets/icon.png" --out "$ICONSET_DIR/icon_128x128.png" >/dev/null
  sips -z 256 256   "$ROOT_DIR/assets/icon.png" --out "$ICONSET_DIR/icon_128x128@2x.png" >/dev/null
  sips -z 256 256   "$ROOT_DIR/assets/icon.png" --out "$ICONSET_DIR/icon_256x256.png" >/dev/null
  sips -z 512 512   "$ROOT_DIR/assets/icon.png" --out "$ICONSET_DIR/icon_256x256@2x.png" >/dev/null
  sips -z 512 512   "$ROOT_DIR/assets/icon.png" --out "$ICONSET_DIR/icon_512x512.png" >/dev/null
  sips -z 1024 1024 "$ROOT_DIR/assets/icon.png" --out "$ICONSET_DIR/icon_512x512@2x.png" >/dev/null
  iconutil -c icns "$ICONSET_DIR" -o "$ROOT_DIR/assets/icon.icns"
  if [ -f "$ROOT_DIR/assets/icon.icns" ]; then
    ICON_ARG="--icon $ROOT_DIR/assets/icon.icns"
  fi
fi

pyinstaller \
  --noconfirm \
  --clean \
  --windowed \
  --hidden-import requests \
  --collect-data faster_whisper \
  $ICON_ARG \
  --name "WhisperSRT" \
  "$ROOT_DIR/app.py"

if [ -f "$ROOT_DIR/assets/icon.png" ]; then
  APP_ICON_DST="$ROOT_DIR/dist/WhisperSRT.app/Contents/Resources/icon.png"
  cp "$ROOT_DIR/assets/icon.png" "$APP_ICON_DST"
  /usr/libexec/PlistBuddy -c "Set :CFBundleIconFile icon.png" "$ROOT_DIR/dist/WhisperSRT.app/Contents/Info.plist" || true
fi

echo "App built at: $ROOT_DIR/dist/WhisperSRT.app"

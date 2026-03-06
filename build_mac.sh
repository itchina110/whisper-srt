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

pyinstaller \
  --noconfirm \
  --clean \
  --windowed \
  --hidden-import requests \
  --collect-data faster_whisper \
  --name "OfflineSubtitleGenerator" \
  "$ROOT_DIR/app.py"

echo "App built at: $ROOT_DIR/dist/OfflineSubtitleGenerator.app"

#!/bin/sh
# Kanga launcher for macOS (Kanga.command) and Linux (Kanga.sh).
#
# Starts the Python that ships in app/runtime with KANGA_ROOT = this folder, so
# nothing is installed on the computer and everything stays on the drive.
# Double-click it (macOS: right-click > Open the first time), or run it from a
# terminal:  ./Kanga.sh          desktop app
#            ./Kanga.sh serve    headless server on http://127.0.0.1:8300
#            ./Kanga.sh doctor   diagnostics

HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$HERE/app/runtime/bin/python3"
URL="http://127.0.0.1:8300"

open_url() {
  if [ "$(uname)" = "Darwin" ]; then open "$1"; else xdg-open "$1" >/dev/null 2>&1 & fi
}

if [ "$(uname)" = "Darwin" ]; then
  # A downloaded zip marks every file as quarantined, which makes macOS refuse
  # Kanga's own engines (llama.cpp, ffmpeg...). Clear that flag for this folder only.
  xattr -dr com.apple.quarantine "$HERE" 2>/dev/null
fi

if [ ! -x "$PY" ]; then
  echo "Kanga: the bundled Python was not found ($PY)."
  echo "Unpack the whole Kanga archive and run this file from inside its folder."
  exit 1
fi

# Already running: just show it.
if [ $# -eq 0 ] && command -v curl >/dev/null 2>&1 && curl -fs "$URL/api/health" >/dev/null 2>&1; then
  open_url "$URL"
  exit 0
fi

export KANGA_ROOT="$HERE"
export PYTHONPATH="$HERE/app"
export PYTHONNOUSERSITE=1
cd "$HERE" || exit 1
exec "$PY" -m kanga "$@"

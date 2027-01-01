#!/usr/bin/env bash
# Makes every 3D file of the web page, or only the venues you name: ./bake_all.sh hall stage
# Needs Blender 5.2 (set BLENDER to its path), uv, and `npm install` in web/ for the lettering font.
set -euo pipefail
cd "$(dirname "$0")"
BLENDER="${BLENDER:-/c/Program Files/Blender Foundation/Blender 5.2/blender.exe}"

font=.work/barlow-condensed-700.ttf
if [ ! -f "$font" ]; then
  mkdir -p .work
  uv run --no-project --with fonttools --with brotli python - "$font" <<'PY'
import sys
from fontTools.ttLib import TTFont

font = TTFont("../web/node_modules/@fontsource/barlow-condensed/files/barlow-condensed-latin-700-normal.woff2")
font.flavor = None
font.save(sys.argv[1])
PY
fi

run() {
  local log=.work/last.log
  "$BLENDER" -b --factory-startup --python-exit-code 1 -P "$@" > "$log" 2>&1 || { tail -40 "$log"; exit 1; }
  grep RESULT "$log"
}

if [ $# -eq 0 ]; then
  run kit.py -- export pictures
  set -- hall stage ballroom majlis
fi
for venue in "$@"; do run build.py -- "$venue" bake; done

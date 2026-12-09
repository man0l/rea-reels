#!/usr/bin/env bash
# Run the format-teardown CLI inside its venv, creating the venv on first use.
#   scripts/ft.sh new ricks-clips --lens core,animated
#   scripts/ft.sh rank ricks-clips https://www.youtube.com/@RicksClips3000/shorts --top 8
#   scripts/ft.sh run ricks-clips
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
FT_HOME="${FT_HOME:-/paperclip/instances/default/data/format-teardown/${PAPERCLIP_COMPANY_ID:-default}}"
VENV="$FT_HOME/venv"
REQ="yt-dlp imageio-ffmpeg faster-whisper pillow"
if [ ! -x "$VENV/bin/python" ] || ! "$VENV/bin/python" -c "import yt_dlp, imageio_ffmpeg, faster_whisper, PIL" 2>/dev/null; then
  mkdir -p "$FT_HOME"
  python3 -m venv --without-pip "$VENV"
  curl -sS https://bootstrap.pypa.io/get-pip.py -o "$FT_HOME/get-pip.py"
  "$VENV/bin/python" "$FT_HOME/get-pip.py" -q
  "$VENV/bin/pip" install -q $REQ
fi
export FT_HOME
exec "$VENV/bin/python" "$DIR/ft.py" "$@"

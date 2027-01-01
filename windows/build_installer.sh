#!/usr/bin/env bash
# Build FicNarrator-Setup.exe on Linux with Wine, MinGW, and NSIS.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BUILD="${FIC_WIN_BUILD:-/tmp/fic-win-build}"
DIST="$ROOT/dist"
STAGE="$DIST/stage"
DOWNLOADS="$BUILD/downloads"
PYTHON_NUPKG="$DOWNLOADS/python.nupkg"
FFMPEG_ZIP="$DOWNLOADS/ffmpeg.zip"

mkdir -p "$DOWNLOADS" "$DIST"
rm -rf "$STAGE"
mkdir -p "$STAGE/python" "$STAGE/ffmpeg" "$STAGE/app"

if [[ ! -f "$PYTHON_NUPKG" ]]; then
  curl -fL --retry 3 -o "$PYTHON_NUPKG" "https://globalcdn.nuget.org/packages/python.3.11.9.nupkg"
fi
if [[ ! -f "$FFMPEG_ZIP" ]]; then
  curl -fL --retry 3 -o "$FFMPEG_ZIP" "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
fi

rm -rf "$BUILD/python-nupkg" "$BUILD/ffmpeg"
mkdir -p "$BUILD/python-nupkg" "$BUILD/ffmpeg"
unzip -q -o "$PYTHON_NUPKG" -d "$BUILD/python-nupkg"
unzip -q -o "$FFMPEG_ZIP" -d "$BUILD/ffmpeg"
cp -a "$BUILD/python-nupkg/tools/." "$STAGE/python/"
FFMPEG_BIN="$(find "$BUILD/ffmpeg" -type f -name ffmpeg.exe | head -1)"
FFPROBE_BIN="$(find "$BUILD/ffmpeg" -type f -name ffprobe.exe | head -1)"
cp "$FFMPEG_BIN" "$STAGE/ffmpeg/ffmpeg.exe"
cp "$FFPROBE_BIN" "$STAGE/ffmpeg/ffprobe.exe"
CLOUDFLARED="$DOWNLOADS/cloudflared.exe"
if [[ ! -f "$CLOUDFLARED" ]]; then
  curl -fL --retry 3 -o "$CLOUDFLARED" "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
fi
cp "$CLOUDFLARED" "$STAGE/cloudflared.exe"

cp -a "$ROOT/server/ficnarrator" "$STAGE/app/ficnarrator"
cp "$ROOT/server/desktop_main.py" "$STAGE/app/desktop_main.py"
find "$STAGE/app" -name '__pycache__' -type d -prune -exec rm -rf {} +

export WINEDEBUG=-all
wine "$STAGE/python/python.exe" -m pip install --disable-pip-version-check -q \
  -r "$ROOT/server/requirements.txt" \
  pywebview pystray

x86_64-w64-mingw32-gcc -municode -mwindows -O2 -o "$STAGE/FicNarrator.exe" "$ROOT/windows/launcher.c"
x86_64-w64-mingw32-gcc -municode -mwindows -O2 -o "$STAGE/FicNarratorUpdate.exe" "$ROOT/windows/updater.c" -lshell32
(
  cd "$ROOT/windows"
  x86_64-w64-mingw32-windres firewall.rc -o /tmp/fic-firewall.o
  x86_64-w64-mingw32-gcc -municode -mwindows -O2 -o "$STAGE/FicNarratorFirewall.exe" firewall.c /tmp/fic-firewall.o
)

mkdir -p "$DIST"
rm -f "$DIST/FicNarrator-Setup.exe"
(
  cd "$ROOT/windows"
  makensis installer.nsi
)

ls -lh "$DIST/FicNarrator-Setup.exe"
sha256sum "$DIST/FicNarrator-Setup.exe"

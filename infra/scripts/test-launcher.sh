#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
dest="$tmp/Desktop/Personal HQ.app"
HQ_LAUNCHER_DEST="$dest" HQ_LAUNCHER_ICON=0 sh infra/scripts/install-launcher.sh
test -x "$dest/Contents/MacOS/launch"
grep -q "com.personalhq.launcher" "$dest/Contents/Info.plist"
grep -q "<key>LSUIElement</key>" "$dest/Contents/Info.plist"
test "$(cat "$dest/Contents/Resources/repo.path")" = "$PWD"
# Second install is idempotent.
HQ_LAUNCHER_DEST="$dest" HQ_LAUNCHER_ICON=0 sh infra/scripts/install-launcher.sh
# A foreign bundle is refused.
mkdir -p "$tmp/foreign.app/Contents"
printf '<plist><dict><key>CFBundleIdentifier</key><string>com.example.other</string></dict></plist>' > "$tmp/foreign.app/Contents/Info.plist"
if HQ_LAUNCHER_DEST="$tmp/foreign.app" HQ_LAUNCHER_ICON=0 sh infra/scripts/install-launcher.sh 2>/dev/null; then
  echo "foreign bundle was overwritten" >&2
  exit 1
fi
echo "launcher bundle passed"

#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
repo=$PWD
dest=${HQ_LAUNCHER_DEST:-"$HOME/Desktop/Personal HQ.app"}

if [ -e "$dest" ]; then
  if [ ! -f "$dest/Contents/Info.plist" ] ||
    ! grep -q "com.personalhq.launcher" "$dest/Contents/Info.plist"; then
    echo "Refusing to overwrite $dest: it is not a Personal HQ launcher." >&2
    exit 1
  fi
fi

mkdir -p "$dest/Contents/MacOS" "$dest/Contents/Resources"
cp infra/launcher/launch.sh "$dest/Contents/MacOS/launch"
chmod +x "$dest/Contents/MacOS/launch"
printf '%s\n' "$repo" > "$dest/Contents/Resources/repo.path"

cat > "$dest/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleIdentifier</key>
  <string>com.personalhq.launcher</string>
  <key>CFBundleName</key>
  <string>Personal HQ</string>
  <key>CFBundleDisplayName</key>
  <string>Personal HQ</string>
  <key>CFBundleExecutable</key>
  <string>launch</string>
  <key>CFBundleIconFile</key>
  <string>AppIcon</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>CFBundleShortVersionString</key>
  <string>1.0</string>
  <key>CFBundleVersion</key>
  <string>1</string>
  <key>LSUIElement</key>
  <true/>
</dict>
</plist>
PLIST

make_icon() {
  command -v swiftc >/dev/null 2>&1 || return 1
  command -v iconutil >/dev/null 2>&1 || return 1
  tmp=$(mktemp -d)
  if ! swiftc -framework AppKit infra/launcher/make-icon.swift \
    -o "$tmp/make-icon" >/dev/null 2>&1; then
    rm -rf "$tmp"
    return 1
  fi
  if ! "$tmp/make-icon" "$tmp/icon.png" >/dev/null 2>&1; then
    rm -rf "$tmp"
    return 1
  fi
  iconset="$tmp/AppIcon.iconset"
  mkdir -p "$iconset"
  for size in 16 32 128 256 512; do
    if ! sips -z "$size" "$size" "$tmp/icon.png" \
      --out "$iconset/icon_${size}x${size}.png" >/dev/null; then
      rm -rf "$tmp"
      return 1
    fi
    double=$((size * 2))
    if ! sips -z "$double" "$double" "$tmp/icon.png" \
      --out "$iconset/icon_${size}x${size}@2x.png" >/dev/null; then
      rm -rf "$tmp"
      return 1
    fi
  done
  if ! iconutil -c icns "$iconset" -o "$dest/Contents/Resources/AppIcon.icns"; then
    rm -rf "$tmp"
    return 1
  fi
  rm -rf "$tmp"
}

if [ "${HQ_LAUNCHER_ICON:-1}" != "0" ]; then
  if ! make_icon; then
    echo "warning: could not render the app icon; using the system default." >&2
  fi
fi

echo "Installed $dest"

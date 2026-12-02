#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "==> Building ResumeForge Studio release binary via SwiftPM..."
swift build -c release

BUILD_BIN_DIR="$(swift build -c release --show-bin-path)"
BIN_PATH="$BUILD_BIN_DIR/ResumeForgeStudio"
if [[ ! -f "$BIN_PATH" ]]; then
    BIN_PATH="$SCRIPT_DIR/.build/release/ResumeForgeStudio"
fi

DEFAULT_APP_DEST="/Applications/ResumeForge Studio.app"
APP_DEST="${1:-${APP_DEST:-$DEFAULT_APP_DEST}}"
if [[ "$APP_DEST" == "$DEFAULT_APP_DEST" && ! -w "/Applications" ]]; then
    APP_DEST="$HOME/Applications/ResumeForge Studio.app"
fi

echo "==> Bundling into $APP_DEST..."
mkdir -p "$APP_DEST/Contents/MacOS"
mkdir -p "$APP_DEST/Contents/Resources"

cp "$BIN_PATH" "$APP_DEST/Contents/MacOS/ResumeForgeStudio"
cp "$SCRIPT_DIR/AppIcon.icns" "$APP_DEST/Contents/Resources/AppIcon.icns"
cp "$SCRIPT_DIR/Info.plist" "$APP_DEST/Contents/Info.plist"

echo "==> Applying ad-hoc code signature..."
codesign --force --deep -s - "$APP_DEST"

LSREGISTER="/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister"
if [[ -x "$LSREGISTER" ]]; then
    echo "==> Refreshing LaunchServices database..."
    "$LSREGISTER" -f -u "$APP_DEST" 2>/dev/null || true
    "$LSREGISTER" -f "$APP_DEST"
fi

touch "$APP_DEST"
if [[ "${SKIP_DOCK_RESTART:-0}" != "1" ]]; then
    echo "==> Refreshing macOS Dock..."
    killall Dock 2>/dev/null || true
fi

echo "✓ Build and bundling successful: $APP_DEST"

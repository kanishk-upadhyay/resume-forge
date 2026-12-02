#!/usr/bin/env bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "==> Building ResumeForge Studio release binary via SwiftPM..."
swift build -c release

BIN_PATH="$SCRIPT_DIR/.build/release/ResumeForgeStudio"
APP_DEST="/Applications/ResumeForge Studio.app"

echo "==> Bundling into $APP_DEST..."
mkdir -p "$APP_DEST/Contents/MacOS"
mkdir -p "$APP_DEST/Contents/Resources"

cp "$BIN_PATH" "$APP_DEST/Contents/MacOS/ResumeForgeStudio"
cp "$SCRIPT_DIR/AppIcon.icns" "$APP_DEST/Contents/Resources/AppIcon.icns"
cp "$SCRIPT_DIR/Info.plist" "$APP_DEST/Contents/Info.plist"

echo "==> Applying ad-hoc code signature..."
codesign --force --deep -s - "$APP_DEST"

echo "==> Refreshing LaunchServices database..."
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f -u "$APP_DEST" 2>/dev/null || true
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP_DEST"

touch "$APP_DEST"
echo "==> Refreshing macOS Dock..."
killall Dock 2>/dev/null || true

echo "✓ Build and bundling successful: $APP_DEST"

#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
# 配布用ディスクイメージ（.dmg）を作る。
#   使い方（プロジェクトのディレクトリで）:  tools/make_dmg.sh 0.2.0
# 必要なもの: .venv-build（Python 3.14 と pyinstaller、pillow）、create-dmg（brew install create-dmg）
set -euo pipefail
cd "$(dirname "$0")/.."

VERSION="${1:?バージョンを指定してください（例：tools/make_dmg.sh 0.2.0）}"
PY=.venv-build/bin/python
[ -x "$PY" ] || { echo "中止: .venv-build がありません"; exit 1; }
command -v create-dmg >/dev/null || { echo "中止: create-dmg がありません（brew install create-dmg）"; exit 1; }

# 動作中のアプリや、開いたままのディスクイメージがあると、作り直しに失敗する
pkill -f Gyoseki 2>/dev/null || true
hdiutil detach /Volumes/Gyoseki -force 2>/dev/null || true

echo "== 0. ライセンス文書"
[ -f LICENSE ] || { echo "中止: LICENSE がありません"; exit 1; }
"$PY" tools/make_notices.py
tools/dmg/fetch_fonts.sh
"$PY" tools/dmg/make_icon.py

echo "== 1. アプリのビルド"
rm -rf build dist
# --specpath を分けるのは、生成される spec で管理下の Gyoseki.spec を上書きしないため
"$PY" -m PyInstaller --noconfirm --windowed --name Gyoseki --specpath /tmp/gyoseki-spec \
  --icon "$PWD/dmg_assets/Gyoseki.icns" \
  --osx-bundle-identifier net.kumecchi.gyoseki \
  --add-data "$PWD/app/templates:app/templates" --add-data "$PWD/app/seed:app/seed" \
  --add-data "$PWD/LICENSE:legal" --add-data "$PWD/THIRD_PARTY_NOTICES.txt:legal" \
  --exclude-module PIL \
  --hidden-import sqlalchemy.dialects.sqlite --hidden-import sqlalchemy.dialects.mysql \
  launcher.py > /tmp/pyinstaller.log 2>&1 || { tail -20 /tmp/pyinstaller.log; exit 1; }
file dist/Gyoseki.app/Contents/MacOS/Gyoseki
if grep -q 'icon-windowed' dist/Gyoseki.app/Contents/Info.plist; then
  echo "中止: アプリのアイコンが既定のままです（--icon が適用されていません）"; exit 1
fi
ls dist/Gyoseki.app/Contents/Resources/*.icns

echo "-- 日本語ローカライズと版数の設定"
mkdir -p dist/Gyoseki.app/Contents/Resources/ja.lproj
cp assets/ja.lproj/InfoPlist.strings assets/ja.lproj/Localizable.strings \
  dist/Gyoseki.app/Contents/Resources/ja.lproj/
PLIST=dist/Gyoseki.app/Contents/Info.plist
/usr/libexec/PlistBuddy -c "Add :CFBundleDevelopmentRegion string ja" "$PLIST" 2>/dev/null \
  || /usr/libexec/PlistBuddy -c "Set :CFBundleDevelopmentRegion ja" "$PLIST"
/usr/libexec/PlistBuddy -c "Add :CFBundleLocalizations array" "$PLIST" 2>/dev/null || true
/usr/libexec/PlistBuddy -c "Add :CFBundleLocalizations:0 string ja" "$PLIST" 2>/dev/null \
  || /usr/libexec/PlistBuddy -c "Set :CFBundleLocalizations:0 ja" "$PLIST"
/usr/libexec/PlistBuddy -c "Add :CFBundleShortVersionString string $VERSION" "$PLIST" 2>/dev/null \
  || /usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $VERSION" "$PLIST"
codesign --force --deep --sign - dist/Gyoseki.app
codesign --verify --deep --strict dist/Gyoseki.app
ls dist/Gyoseki.app/Contents/Resources/ja.lproj/

echo "-- 同梱の共有ライブラリの点検（想定外のものがあれば表示）"
UNKNOWN=$(find dist/Gyoseki.app -name '*.dylib' | sed 's|.*/||' \
  | grep -v -E '^(libssl|libcrypto|libsqlite3|libz|liblzma|libmpdec|libzstd)[.]' || true)
if [ -n "$UNKNOWN" ]; then echo "要確認（THIRD_PARTY_NOTICES に未記載）:"; echo "$UNKNOWN"; else echo "想定内のみ"; fi
find dist/Gyoseki.app -path '*legal*' -type f | sed 's|.*/dist/||'

echo "== 2. 背景"
"$PY" tools/dmg/make_background.py

echo "== 3. ディスクイメージ"
rm -rf dmg_src && mkdir dmg_src
cp -R dist/Gyoseki.app dmg_src/
cp "tools/dmg/はじめにお読みください.txt" dmg_src/
DMG="Gyoseki-${VERSION}.dmg"
rm -f "$DMG"
create-dmg \
  --volname "Gyoseki" \
  --background "dmg_assets/background.tiff" \
  --window-pos 200 100 --window-size 640 490 \
  --icon-size 96 \
  --icon "はじめにお読みください.txt" 320 120 \
  --icon "Gyoseki.app" 170 300 \
  --app-drop-link 470 300 \
  --volicon "dmg_assets/Gyoseki.icns" \
  --hide-extension "Gyoseki.app" \
  --no-internet-enable \
  "$DMG" dmg_src > /tmp/create-dmg.log 2>&1 || { tail -20 /tmp/create-dmg.log; exit 1; }

echo "== 完了"
ls -lh "$DMG"
shasum -a 256 "$DMG"

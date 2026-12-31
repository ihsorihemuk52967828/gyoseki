#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
# アイコンと背景画像に使う、Noto Sans / Noto Serif（日本語、SIL Open Font License 1.1）を取得する。
set -euo pipefail
cd "$(dirname "$0")/../.."
DIR=dmg_assets/fonts
BASE=https://raw.githubusercontent.com/notofonts/noto-cjk/main
mkdir -p "$DIR"
get() {   # 保存名 取得先
  if [ -s "$DIR/$1" ] && [ "$(stat -f%z "$DIR/$1")" -gt 10000000 ]; then return; fi
  echo "取得中: $1"
  curl -fL --retry 3 -o "$DIR/$1.part" "$BASE/$2" && mv "$DIR/$1.part" "$DIR/$1"
  [ "$(stat -f%z "$DIR/$1")" -gt 10000000 ] || { echo "中止: $1 が小さすぎます"; rm -f "$DIR/$1"; exit 1; }
}
get NotoSansCJKjp-Black.otf Sans/OTF/Japanese/NotoSansCJKjp-Black.otf
get NotoSansCJKjp-Bold.otf  Sans/OTF/Japanese/NotoSansCJKjp-Bold.otf
get NotoSerifCJKjp-Black.otf Serif/OTF/Japanese/NotoSerifCJKjp-Black.otf
echo "フォントがそろいました"

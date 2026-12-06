# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""ディスクイメージの背景（インストールの案内）を作る。使い方: .venv-build/bin/python tools/dmg/make_background.py"""
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONTS = ["dmg_assets/fonts/NotoSansCJKjp-Bold.otf"]   # Noto Sans JP（SIL Open Font License 1.1）
OUT = Path("dmg_assets")


def font(size):
    for f in FONTS:
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            pass
    raise SystemExit("日本語フォントが見つかりません")


def draw(scale):
    W, H = 640 * scale, 400 * scale
    s = lambda v: int(v * scale)
    img = Image.new("RGB", (W, H), "#f4f6fa")
    d = ImageDraw.Draw(img)
    c = lambda y, text, size, fill: d.text((W // 2, s(y)), text, font=font(s(size)), fill=fill, anchor="mm")

    d.rounded_rectangle([s(40), s(18), s(600), s(64)], radius=s(10),
                        fill="#fff4d6", outline="#e0b84c", width=s(2))
    c(41, "① まず、下の「はじめにお読みください」を開いてください", 17, "#7a5200")
    d.line([(s(40), s(200)), (s(600), s(200))], fill="#d5dae3", width=s(2))
    c(226, "② ResearchProfile を Applications へドラッグ", 18, "#1d2330")
    y = s(300)
    d.line([(s(265), y), (s(375), y)], fill="#1f5fbf", width=s(5))
    d.polygon([(s(375), y - s(14)), (s(402), y), (s(375), y + s(14))], fill="#1f5fbf")
    return img


OUT.mkdir(exist_ok=True)
draw(1).save(OUT / "bg.png")
draw(2).save(OUT / "bg@2x.png")
subprocess.run(["tiffutil", "-cathidpicheck", str(OUT / "bg.png"), str(OUT / "bg@2x.png"),
                "-out", str(OUT / "background.tiff")], check=True, capture_output=True)
print("背景を作りました")

# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""アプリのアイコン（ResearchProfile.icns）を作る。青い角丸の四角に、白い「業」の文字。

使い方:
  .venv-build/bin/python tools/dmg/make_icon.py             アイコン（.icns）を作る
  .venv-build/bin/python tools/dmg/make_icon.py --compare   ゴシック体と明朝体の見本（PNG）だけを作る
フォント（Noto、SIL Open Font License 1.1）は、tools/dmg/fetch_fonts.sh で取得する。
"""
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path("dmg_assets")
FONTS = {"sans": OUT / "fonts" / "NotoSansCJKjp-Black.otf",
         "serif": OUT / "fonts" / "NotoSerifCJKjp-Black.otf"}
DEFAULT_STYLE = "sans"
CHAR = "業"
CHAR_SIZE = 540
S = 1024      # 仕上がりの大きさ
SS = 2        # 作図の倍率（縁をなめらかにする）
W = S * SS


def px(v):
    return int(v * SS)


def shadow_layer(box, radius, alpha, blur):
    mask = Image.new("L", (W, W), 0)
    ImageDraw.Draw(mask).rounded_rectangle([px(v) for v in box], radius=px(radius), fill=alpha)
    mask = mask.filter(ImageFilter.GaussianBlur(px(blur)))
    layer = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    layer.putalpha(mask)
    return layer


def draw(style):
    font_path = FONTS[style]
    if not font_path.exists():
        sys.exit(f"フォントがありません。tools/dmg/fetch_fonts.sh を実行してください：{font_path}")

    canvas = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    canvas = Image.alpha_composite(canvas, shadow_layer((100, 112, 924, 936), 185, 110, 14))
    gradient = Image.new("RGBA", (W, W))
    gd = ImageDraw.Draw(gradient)
    top, bottom = (58, 124, 224), (24, 70, 156)
    for y in range(W):
        t = y / (W - 1)
        gd.line([(0, y), (W, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)) + (255,))
    body = Image.new("L", (W, W), 0)
    ImageDraw.Draw(body).rounded_rectangle([px(100), px(100), px(924), px(924)], radius=px(185), fill=255)
    canvas.paste(gradient, (0, 0), body)

    # 文字（字の見た目の中心を、四角の中心に合わせる）
    font = ImageFont.truetype(str(font_path), px(CHAR_SIZE))
    box = font.getbbox(CHAR)
    pos = (px(512) - (box[0] + box[2]) / 2, px(512) - (box[1] + box[3]) / 2)
    mask = Image.new("L", (W, W), 0)
    ImageDraw.Draw(mask).text((pos[0], pos[1] + px(10)), CHAR, font=font, fill=120)
    mask = mask.filter(ImageFilter.GaussianBlur(px(8)))
    shade = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    shade.putalpha(mask)
    canvas = Image.alpha_composite(canvas, shade)
    ImageDraw.Draw(canvas).text(pos, CHAR, font=font, fill=(255, 255, 255, 255))
    return canvas.resize((S, S), Image.LANCZOS)


def main():
    OUT.mkdir(exist_ok=True)
    if "--compare" in sys.argv:
        for style in FONTS:
            draw(style).save(OUT / f"icon_{style}.png")
        print("見本を作りました：dmg_assets/icon_sans.png、dmg_assets/icon_serif.png")
        return

    base = draw(DEFAULT_STYLE)
    iconset = OUT / "ResearchProfile.iconset"
    shutil.rmtree(iconset, ignore_errors=True)
    iconset.mkdir()
    for size in (16, 32, 128, 256, 512):
        base.resize((size, size), Image.LANCZOS).save(iconset / f"icon_{size}x{size}.png")
        base.resize((size * 2, size * 2), Image.LANCZOS).save(iconset / f"icon_{size}x{size}@2x.png")
    base.save(OUT / "icon_preview.png")
    subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(OUT / "ResearchProfile.icns")], check=True)
    shutil.rmtree(iconset)
    print(f"アイコンを作りました（{DEFAULT_STYLE}）：dmg_assets/ResearchProfile.icns")


if __name__ == "__main__":
    main()

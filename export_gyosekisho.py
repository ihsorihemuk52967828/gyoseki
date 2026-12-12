# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""教育研究業績書をExcelに書き出す。

使い方:
    python export_gyosekisho.py                       # 和暦で ~/Downloads に出力
    python export_gyosekisho.py --era seireki         # 西暦で出力
    python export_gyosekisho.py --out /path/file.xlsx --researcher-id 1
"""
import argparse
import datetime
import os

from app import create_app
from app.services.export_gyosekisho import export_to_file


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--researcher-id", type=int, default=1)
    p.add_argument("--era", choices=["wareki", "seireki"], default="wareki",
                   help="年号の方式（既定: wareki=和暦）")
    p.add_argument("--out")
    args = p.parse_args()
    out = args.out or os.path.expanduser(
        f"~/Downloads/教育研究業績書_{datetime.date.today():%Y%m%d}.xlsx"
    )
    app = create_app()
    with app.app_context():
        export_to_file(args.researcher_id, out, era=args.era)
    print("書き出しました:", out)


if __name__ == "__main__":
    main()

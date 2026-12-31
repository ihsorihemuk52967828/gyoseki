# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""履歴書をExcelに書き出す。

使い方:
    python export_rirekisho.py                         # 西暦で ~/Downloads に出力
    python export_rirekisho.py --era wareki            # 和暦で出力
    python export_rirekisho.py --gender 男 --health "良好" --nickname "山田 太郎"

性別・健康状態・学内通称は、DBに項目がないため、必要なときだけ引数で指定する
（省略すると空欄。Excelで直接入力してもよい）。
"""
import argparse
import datetime
import os

from app import create_app
from app.services.export_rirekisho import export_to_file


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--researcher-id", type=int, default=1)
    p.add_argument("--era", choices=["seireki", "wareki"], default="seireki",
                   help="年号の方式（既定: seireki=西暦。様式の記入要領は西暦）")
    p.add_argument("--gender")
    p.add_argument("--health")
    p.add_argument("--nickname")
    p.add_argument("--nickname-kana")
    p.add_argument("--out")
    args = p.parse_args()
    out = args.out or os.path.expanduser(
        f"~/Downloads/履歴書_{datetime.date.today():%Y%m%d}.xlsx"
    )
    app = create_app()
    with app.app_context():
        export_to_file(
            args.researcher_id, out, era=args.era,
            gender=args.gender, health=args.health,
            nickname=args.nickname, nickname_kana=args.nickname_kana,
        )
    print("書き出しました:", out)


if __name__ == "__main__":
    main()

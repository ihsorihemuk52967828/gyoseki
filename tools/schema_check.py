#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""モデルの構造とデータベースを照合する（MariaDB 版の導入・更新用）。

既定は報告だけ。--apply を付けると、不足しているテーブルと列を追加する。
既存のテーブル・列・データは変更しない。型の違いは見ない。
--seed を付けると、マスターデータの投入も行う（入っていれば何もしない）。

戻り値：0＝一致（または追加が完了）、1＝異常、2＝不足があり未適用。

使い方：.venv/bin/python tools/schema_check.py [--apply] [--seed]
（.env の接続設定でデータベースへ接続する。個人利用モードでは使わない。）
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app          # noqa: E402
from app import bootstrap           # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="モデルとデータベースの構造を照合する")
    parser.add_argument("--apply", action="store_true",
                        help="不足しているテーブルと列を追加する")
    parser.add_argument("--seed", action="store_true",
                        help="マスターデータを投入する（入っていれば何もしない）")
    args = parser.parse_args()

    app = create_app()
    if app.config.get("STANDALONE"):
        print("個人利用モード（SQLite）では、この道具は不要です。")
        return 1

    with app.app_context():
        diffs = bootstrap.schema_diffs()
        if diffs:
            print("モデルにあって、データベースにないものがあります：")
            for table_name, column_name in diffs:
                if column_name is None:
                    print(f"  テーブル {table_name}（全体）")
                else:
                    print(f"  {table_name}.{column_name}")
            if not args.apply:
                print("追加するには --apply を付けて実行してください。")
                print("（追加の前に、データベースの控えを取ってください）")
                return 2
            from sqlalchemy.exc import OperationalError

            try:
                bootstrap.apply_schema_diffs(diffs)
            except OperationalError as exc:
                if "1142" in str(exc) or "denied" in str(exc).lower():
                    print("接続中のアカウントに、構造を変える権限（ALTER）がありません。")
                    print("アプリ用のアカウントでは通常そうなっています。")
                    print("管理者（root など）の接続で、この道具をもう一度実行してください。")
                    return 1
                raise
            remaining = bootstrap.schema_diffs()
            if remaining:
                print("追加できませんでした：", remaining)
                return 1
            print("不足分を追加しました。")
        else:
            print("データベースの構造は、モデルと一致しています。")

        if args.seed:
            bootstrap.seed_master()
            print("マスターデータを確認しました。")
    return 0


if __name__ == "__main__":
    sys.exit(main())

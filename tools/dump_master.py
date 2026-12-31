# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""db/master.sql（mysqldump形式）を、app/seed/master.json に変換する。

MariaDB も .env も不要。master.sql の INSERT 文を、MySQL特有のエスケープ（\\' など）を
直したうえで、メモリ上のSQLiteに流し込み、その内容をJSONに書き出す。
最後に、master.sql の INSERT 件数と照合する。

使い方:  PYTHONPATH=. python tools/dump_master.py
"""
import datetime
import decimal
import json
import os
import pathlib
import re
from collections import defaultdict

os.environ.setdefault("FLASK_SECRET_KEY", "tool")   # app.config を読み込むためだけの値

from sqlalchemy import create_engine  # noqa: E402

from app.extensions import db  # noqa: E402
import app.models  # noqa: E402,F401  全モデルを読み込む

ESC = {"n": "\n", "r": "\r", "t": "\t", "0": "\0", "Z": "\x1a", "b": "\b"}


def convert(line):
    """INSERT文1行の、MySQL式の文字列エスケープをSQLite式に直す。"""
    out, i, in_str = [], 0, False
    while i < len(line):
        c = line[i]
        if not in_str:
            out.append(c)
            in_str = c == "'"
        elif c == "\\":
            i += 1
            ch = ESC.get(line[i], line[i])
            out.append("''" if ch == "'" else ch)
        elif c == "'":
            if line[i + 1:i + 2] == "'":
                out.append("''")
                i += 1
            else:
                out.append("'")
                in_str = False
        else:
            out.append(c)
        i += 1
    return "".join(out)


def enc(value):
    if isinstance(value, (datetime.datetime, datetime.date)):
        return value.isoformat()
    if isinstance(value, decimal.Decimal):
        return str(value)
    return value


inserts = defaultdict(list)
for line in pathlib.Path("db/master.sql").read_text(encoding="utf-8").splitlines():
    m = re.match(r"^INSERT INTO `(\w+)`", line)
    if m:
        inserts[m.group(1)].append(line)

engine = create_engine("sqlite://")
db.metadata.create_all(engine)

order = [t.name for t in db.metadata.sorted_tables if t.name in inserts]
ok = True
for missing in sorted(set(inserts) - set(order)):
    print(f"× モデルにない表: {missing}")
    ok = False

with engine.begin() as conn:
    for name in order:
        for line in inserts[name]:
            conn.exec_driver_sql(convert(line))

result = {}
print(f"{'表':36}{'master.sql':>11}{'書き出し':>9}")
with engine.connect() as conn:
    for name in order:
        rows = conn.execute(db.select(db.metadata.tables[name])).mappings().all()
        result[name] = [{k: enc(v) for k, v in row.items()} for row in rows]
        expected = len(inserts[name])
        ok = ok and expected == len(rows)
        mark = "" if expected == len(rows) else "  ← 件数が違います"
        print(f"{name:36}{expected:>11}{len(rows):>9}{mark}")

pathlib.Path("app/seed/master.json").write_text(
    json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print("\n件数はすべて一致" if ok else "\n件数の不一致があります。master.json は使わないでください")

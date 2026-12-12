# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""個人利用モードの初回起動：テーブルとマスターデータを自動で用意する。何度実行しても安全。"""
import datetime
import json
from pathlib import Path

from app.extensions import db
from app.models import AchievementCategory

SEED = Path(__file__).parent / "seed" / "master.json"
SCHEMA_VERSION = 2


def _convert(table, row):
    """JSONの日時文字列を、列の型に合わせて日時に戻す。"""
    out = {}
    for key, value in row.items():
        if isinstance(value, str):
            try:
                py = table.c[key].type.python_type
            except NotImplementedError:
                py = None
            if py is datetime.datetime:
                value = datetime.datetime.fromisoformat(value)
            elif py is datetime.date:
                value = datetime.date.fromisoformat(value)
        out[key] = value
    return out


def _seed_master():
    count = db.session.scalar(db.select(db.func.count()).select_from(AchievementCategory))
    if count:
        return
    data = json.loads(SEED.read_text(encoding="utf-8"))
    for name, rows in data.items():          # JSONは、外部キーの親→子の順
        table = db.metadata.tables[name]
        if rows:
            db.session.execute(table.insert(), [_convert(table, r) for r in rows])
    db.session.commit()


def _migrate_sqlite():
    """古いデータベースを、現在の構造に更新する（何度実行しても安全）。"""
    with db.engine.begin() as conn:
        version = conn.exec_driver_sql("PRAGMA user_version").scalar()
        if version < 2:      # 2：復旧用の符号の列を追加
            cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(admin_users)")}
            if "recovery_code_hash" not in cols:
                conn.exec_driver_sql("ALTER TABLE admin_users ADD COLUMN recovery_code_hash VARCHAR(255)")
        if version < SCHEMA_VERSION:
            conn.exec_driver_sql(f"PRAGMA user_version = {SCHEMA_VERSION}")


def initialize():
    db.create_all()
    if db.engine.dialect.name == "sqlite":
        _migrate_sqlite()
    _seed_master()


def seed_master():
    """マスターデータを投入する（すでに入っていれば何もしない）。"""
    _seed_master()


def schema_diffs():
    """モデルにあって、データベースにないテーブルと列を返す。

    戻り値は (テーブル名, 列名) のリスト。列名が None のものは、テーブルごと無い。
    型の違いは見ない（報告もしない）。
    """
    from sqlalchemy import inspect

    inspector = inspect(db.engine)
    existing_tables = set(inspector.get_table_names())
    diffs = []
    for table in db.metadata.sorted_tables:
        if table.name not in existing_tables:
            diffs.append((table.name, None))
            continue
        existing_columns = {c["name"] for c in inspector.get_columns(table.name)}
        for column in table.columns:
            if column.name not in existing_columns:
                diffs.append((table.name, column.name))
    return diffs


def apply_schema_diffs(diffs):
    """不足しているテーブルと列を追加する。既存のテーブル・列・データは変更しない。"""
    from sqlalchemy.schema import CreateColumn

    preparer = db.engine.dialect.identifier_preparer
    with db.engine.begin() as conn:
        for table_name, column_name in diffs:
            table = db.metadata.tables[table_name]
            if column_name is None:
                table.create(conn, checkfirst=True)
            else:
                definition = CreateColumn(table.c[column_name]).compile(
                    dialect=db.engine.dialect
                )
                conn.exec_driver_sql(
                    f"ALTER TABLE {preparer.quote(table_name)} ADD COLUMN {definition}"
                )

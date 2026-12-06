# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""MariaDB と SQLite の両方で使える列の型。

モデルは、MySQL方言の型の代わりに、このファイルの型を使う。
MariaDB ではこれまでと同じ型、SQLite では対応する型になる。
"""
import sqlite3

from sqlalchemy import Integer, Text, event
from sqlalchemy.dialects.mysql import BIGINT as _BIGINT
from sqlalchemy.dialects.mysql import LONGTEXT as _LONGTEXT
from sqlalchemy.dialects.mysql import TINYINT as _TINYINT
from sqlalchemy.engine import Engine


def BIGINT(unsigned=False):
    # SQLite では INTEGER にしないと、主キーが自動採番されない
    return _BIGINT(unsigned=unsigned).with_variant(Integer(), "sqlite")


TINYINT = _TINYINT().with_variant(Integer(), "sqlite")
LONGTEXT = _LONGTEXT().with_variant(Text(), "sqlite")


@event.listens_for(Engine, "connect")
def _sqlite_pragmas(dbapi_connection, connection_record):
    """SQLite は接続のたびに設定しないと、外部キー（CASCADE）が効かない。"""
    if isinstance(dbapi_connection, sqlite3.Connection):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()

# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""個人利用モードのバックアップと復元（SQLiteのデータベース1つを、zipで保存・復元する）。"""
import io
import json
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

MEMBER = "data.sqlite"
INFO = "backup-info.json"
REQUIRED_TABLES = {"researchers", "admin_users", "achievements", "achievement_categories"}
MAX_DB_BYTES = 1024 * 1024 * 1024
KEEP_AUTO = 5


class RestoreError(Exception):
    pass


def _copy_db(src_path, dst_path):
    """SQLiteのバックアップ機能でコピーする（動作中でも、壊れたコピーにならない）。"""
    src = sqlite3.connect(src_path)
    dst = sqlite3.connect(dst_path)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def make_backup_zip(db_path, schema_version):
    with tempfile.TemporaryDirectory() as tmp:
        snapshot = Path(tmp) / MEMBER
        _copy_db(db_path, snapshot)
        info = {"app": "research-profile", "schema_version": schema_version,
                "created_at": datetime.now().isoformat(timespec="seconds")}
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(snapshot, MEMBER)
            zf.writestr(INFO, json.dumps(info, ensure_ascii=False))
    buf.seek(0)
    return buf


def validate_db(path, max_version):
    try:
        con = sqlite3.connect(Path(path).as_uri() + "?mode=ro", uri=True)
        try:
            if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RestoreError("データベースが壊れています。")
            tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if REQUIRED_TABLES - tables:
                raise RestoreError("このアプリのバックアップではありません。")
            if con.execute("PRAGMA user_version").fetchone()[0] > max_version:
                raise RestoreError("新しいバージョンのアプリで作られたバックアップです。アプリを更新してください。")
            if con.execute("SELECT COUNT(*) FROM admin_users").fetchone()[0] == 0:
                raise RestoreError("管理者のアカウントが含まれていません。")
        finally:
            con.close()
    except sqlite3.DatabaseError:
        raise RestoreError("データベースとして読み込めません。")


def restore(upload_zip, db_path, home, max_version):
    """zipを検査し、現在のデータを .bak に残す。入れ替えは swap() で行う。"""
    try:
        zf = zipfile.ZipFile(upload_zip)
    except zipfile.BadZipFile:
        raise RestoreError("zipファイルではありません。")
    staged = Path(home) / "data.sqlite.restoring"
    with zf:
        try:
            info = zf.getinfo(MEMBER)
        except KeyError:
            raise RestoreError("このアプリのバックアップではありません。")
        if info.file_size > MAX_DB_BYTES:
            raise RestoreError("ファイルが大きすぎます。")
        with zf.open(info) as src, open(staged, "wb") as dst:
            shutil.copyfileobj(src, dst)
    try:
        validate_db(staged, max_version)
    except RestoreError:
        staged.unlink(missing_ok=True)
        raise
    bak = Path(home) / f"data.sqlite.bak-{datetime.now():%Y%m%d-%H%M%S}"
    _copy_db(db_path, bak)
    return staged, bak


def swap(staged, db_path):
    """検査済みのファイルと入れ替える（接続を閉じてから呼ぶ）。"""
    for suffix in ("-wal", "-shm"):
        Path(str(db_path) + suffix).unlink(missing_ok=True)
    Path(staged).replace(db_path)


def auto_backups(home):
    return sorted(Path(home).glob("data.sqlite.bak-*"), reverse=True)


def prune(home):
    for old in auto_backups(home)[KEEP_AUTO:]:
        old.unlink(missing_ok=True)

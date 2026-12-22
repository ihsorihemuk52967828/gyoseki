# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""アプリ版（SQLite）のパスワードと復旧用の符号を、直接データベースへ設定し直す最終手段。

パスワードと復旧用の符号の、両方の記録を失った場合に使う。
アプリを終了した状態で実行すること。実行前に、データベースの控えを取る。

使い方:
    .venv/bin/python tools/reset_local_password.py [データベースのパス]
    （パスを省略すると ~/Documents/Gyoseki/data.sqlite）
"""
import getpass
import re
import secrets
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from werkzeug.security import check_password_hash, generate_password_hash

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"    # app/services/recovery.py と同じ
GROUPS, GROUP_LEN = 5, 4
MIN_PASSWORD_LENGTH = 12
USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]{3,50}$")   # 初期設定・create_admin.py と同じ


def new_code():
    chars = "".join(secrets.choice(ALPHABET) for _ in range(GROUPS * GROUP_LEN))
    return "-".join(chars[i:i + GROUP_LEN] for i in range(0, len(chars), GROUP_LEN))


def normalize(code):
    return re.sub(r"[^A-Z0-9]", "", (code or "").upper())


def main():
    db_path = Path(sys.argv[1]) if len(sys.argv) > 1 else \
        Path.home() / "Documents" / "Gyoseki" / "data.sqlite"
    if not db_path.exists():
        print(f"データベースが見つかりません: {db_path}")
        return 1
    home_dir = db_path.parent

    if (home_dir / "port.json").exists():
        print("Gyoseki.app が起動している可能性があります。")
        answer = input("アプリを終了しましたか？ (y/N): ").strip().lower()
        if answer != "y":
            print("アプリを終了してから、もう一度実行してください。")
            return 1

    # 控えを取る（本体・WAL・SHM をそろえて複製する）
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_dir = home_dir / f"backup-before-reset-{stamp}"
    backup_dir.mkdir()
    for suffix in ("", "-wal", "-shm"):
        src = Path(str(db_path) + suffix)
        if src.exists():
            shutil.copy2(src, backup_dir / src.name)
    print(f"控えを取りました: {backup_dir}")

    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(
            "SELECT user_id, username, role, is_active, must_change_password,"
            " recovery_code_hash IS NOT NULL FROM admin_users ORDER BY user_id"
        ).fetchall()
        if not rows:
            print("利用者が登録されていません。初期設定からやり直してください。")
            return 1
        print("登録されている利用者:")
        for r in rows:
            print(f"  - {r[1]}（権限: {r[2]}、有効: {'はい' if r[3] else 'いいえ'}、"
                  f"復旧用の符号: {'設定あり' if r[5] else 'なし'}）")
        active = [r for r in rows if r[3]]
        if len(active) == 1:
            username = active[0][1]
            print(f"対象: {username}")
        else:
            username = input("対象のユーザー名を入力してください: ").strip()
            if username not in [r[1] for r in rows]:
                print("そのユーザー名は登録されていません。")
                return 1

        # ユーザー名の変更（任意）
        new_username = input(
            "新しいユーザー名（英数字と . _ - の3〜50字。変更しない場合は、そのまま Enter）: "
        ).strip()
        if new_username:
            if not USERNAME_RE.match(new_username):
                print("ユーザー名の形が正しくありません。")
                return 1
            if new_username != username and new_username in [r[1] for r in rows]:
                print("そのユーザー名は、すでに使われています。")
                return 1
        else:
            new_username = username

        while True:
            pw1 = getpass.getpass("新しいパスワード（12文字以上）: ")
            if len(pw1) < MIN_PASSWORD_LENGTH:
                print("12文字以上にしてください。")
                continue
            if pw1 == new_username:
                print("ユーザー名と同じパスワードは使えません。")
                continue
            pw2 = getpass.getpass("もう一度入力してください: ")
            if pw1 != pw2:
                print("一致しません。やり直します。")
                continue
            break

        code = new_code()
        conn.execute(
            "UPDATE admin_users SET username = ?, password_hash = ?, recovery_code_hash = ?,"
            " must_change_password = 0, updated_at = ? WHERE username = ?",
            (new_username, generate_password_hash(pw1),
             generate_password_hash(normalize(code)),
             datetime.now().strftime("%Y-%m-%d %H:%M:%S"), username),
        )
        conn.commit()

        # 設定できたかを照合する
        stored_pw, stored_code = conn.execute(
            "SELECT password_hash, recovery_code_hash FROM admin_users WHERE username = ?",
            (new_username,),
        ).fetchone()
        assert check_password_hash(stored_pw, pw1)
        assert check_password_hash(stored_code, normalize(code))
    finally:
        conn.close()

    print()
    print(f"設定し直しました。ユーザー名は「{new_username}」です。")
    print("新しい復旧用の符号は、次のとおりです。")
    print("（この符号は、ここにしか表示されません）")
    print()
    print(f"    {code}")
    print()
    print("すぐに 1Password へ保存してください。")
    print("アプリを起動し、新しいパスワードでログインしてください。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

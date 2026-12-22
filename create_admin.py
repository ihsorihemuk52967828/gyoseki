# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""最初の管理者アカウントを作る（対話式）。

プロジェクトのディレクトリで、仮想環境を有効にして実行する:
    python create_admin.py

- すでにアカウントがある場合は、何もしない（追加は管理画面の「利用者管理」で行う）。
- 研究者が1人だけ登録されている場合は、その研究者に対応づける。
- 研究者が0人の場合は、氏名を尋ねて、新しい研究者を作る。
- パスワードは、画面に表示しない。12文字以上で、ユーザー名と同じ文字列は使えない。
"""

import re
import sys
from getpass import getpass

from sqlalchemy import func, select
from werkzeug.security import generate_password_hash

from app import create_app
from app.extensions import db

try:
    from app.models import AdminUser, Researcher
except ImportError:  # モデルの置き場所が違う場合の予備
    from app.models.admin import AdminUser
    from app.models.core import Researcher


USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]{3,50}$")
MIN_PASSWORD_LENGTH = 12


def ask(prompt, default=None):
    suffix = f" [{default}]" if default else ""
    value = input(f"{prompt}{suffix}: ").strip()
    return value or (default or "")


def choose_researcher(session):
    researchers = list(
        session.scalars(
            select(Researcher)
            .where(Researcher.deleted_at.is_(None))
            .order_by(Researcher.researcher_id)
        )
    )

    if not researchers:
        name = ""
        while not name:
            name = ask("研究者の氏名（例：山田 太郎）")
        researcher = Researcher(name_ja=name)
        session.add(researcher)
        session.flush()
        print(f"研究者「{name}」を新しく作りました。")
        return researcher

    if len(researchers) == 1:
        researcher = researchers[0]
        answer = ask(
            f"登録済みの研究者「{researcher.name_ja}」に対応づけます。よろしいですか？ (Y/n)",
            "Y",
        )
        if answer.lower() not in ("y", "yes"):
            sys.exit("中止しました。")
        return researcher

    print("研究者が複数います。対応づける番号を選んでください。")
    for r in researchers:
        print(f"  {r.researcher_id}: {r.name_ja}")
    chosen = ask("番号")
    for r in researchers:
        if str(r.researcher_id) == chosen:
            return r
    sys.exit("その番号の研究者はいません。中止しました。")


def ask_username():
    while True:
        username = ask("ログイン用のユーザー名（英数字と . _ - の3〜50字）")
        if USERNAME_RE.match(username):
            return username
        print("  使えない文字、または長さが範囲外です。")


def ask_password(username):
    while True:
        pw1 = getpass(f"パスワード（{MIN_PASSWORD_LENGTH}文字以上）: ")
        if len(pw1) < MIN_PASSWORD_LENGTH:
            print(f"  {MIN_PASSWORD_LENGTH}文字以上にしてください。")
            continue
        if pw1 == username:
            print("  ユーザー名と同じ文字列は使えません。")
            continue
        if pw1 != getpass("パスワード（確認）: "):
            print("  一致しません。もう一度入力してください。")
            continue
        return pw1


def main():
    app = create_app()
    with app.app_context():
        session = db.session

        existing = session.scalar(select(func.count()).select_from(AdminUser))
        if existing:
            print(
                "すでにアカウントがあります。\n"
                "利用者の追加・パスワードの再設定は、ログイン後の「利用者管理」で行ってください。"
            )
            return

        researcher = choose_researcher(session)
        username = ask_username()
        display_name = ask("表示名", researcher.name_ja)
        password = ask_password(username)

        session.add(
            AdminUser(
                username=username,
                display_name=display_name,
                password_hash=generate_password_hash(password),
                role="admin",
                is_active=1,
                researcher_id=researcher.researcher_id,
                must_change_password=0,
            )
        )
        session.commit()
        print(f"管理者「{username}」を作りました（研究者：{researcher.name_ja}）。")


if __name__ == "__main__":
    main()

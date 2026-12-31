# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""個人利用モードの初回起動を、別プロセスで確認する（tests/test_standalone.py から実行）。"""
import re

from app import create_app
from app.extensions import db
from app.models import AchievementCategory, AdminUser, Researcher


def token(client):
    html = client.get("/setup").get_data(as_text=True)
    return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)


app = create_app()
assert app.config["STANDALONE"] and app.config["SESSION_COOKIE_SECURE"] is False
c = app.test_client()

r = c.get("/")
assert r.status_code == 302 and "/setup" in r.headers["Location"], r.status_code
assert c.get("/setup").status_code == 200
assert c.get_cookie("gyoseki_session") is not None, "専用のクッキー名になっていません"
assert 'action="/quit"' in c.get("/setup").get_data(as_text=True), "終了ボタンがありません"

data = dict(csrf_token=token(c), name="山田 太郎", username="yamada",
            password="short", password2="short")
r = c.post("/setup", data=data)
assert r.status_code == 200 and "12文字以上" in r.get_data(as_text=True)

data.update(csrf_token=token(c), password="correct-horse-battery", password2="correct-horse-battery")
r = c.post("/setup", data=data)
assert r.status_code == 200 and "復旧用の符号" in r.get_data(as_text=True), r.status_code

with app.app_context():
    assert db.session.scalar(db.select(db.func.count()).select_from(AdminUser)) == 1
    assert db.session.scalar(db.select(Researcher.name_ja)) == "山田 太郎"
    assert db.session.scalar(db.select(db.func.count()).select_from(AchievementCategory)) == 8

assert c.get("/setup").status_code == 302      # 登録後は、初期設定画面に入れない

app2 = create_app()                            # 2回目の起動でも、マスターが重複しない
with app2.app_context():
    assert db.session.scalar(db.select(db.func.count()).select_from(AchievementCategory)) == 8
print("OK")

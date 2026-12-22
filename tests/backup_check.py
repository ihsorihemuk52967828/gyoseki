# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""バックアップと復元を、別プロセスで確認する（tests/test_backup.py から実行）。"""
import datetime
import io
import time
import zipfile

from app import create_app
from app.extensions import db
from app.models import AdminUser, Person

app = create_app()
app.config["WTF_CSRF_ENABLED"] = False
c = app.test_client()
home = app.config["HOME_DIR"]

pw = "correct-horse-battery"
r = c.post("/setup", data=dict(name="山田 太郎", username="yamada", password=pw, password2=pw))
assert r.status_code == 200 and "復旧用の符号" in r.get_data(as_text=True), r.status_code
with app.app_context():
    admin_id = AdminUser.query.first().user_id


def login():
    with c.session_transaction() as s:
        s["_user_id"] = str(admin_id)
        s["_fresh"] = True
        s["last_activity_at"] = time.time()


def add_person(name):
    with app.app_context():
        now = datetime.datetime.now()
        db.session.add(Person(name_ja=name, created_at=now, updated_at=now))
        db.session.commit()


def names():
    with app.app_context():
        db.session.remove()
        return sorted(p.name_ja for p in Person.query.all())


assert c.post("/backup/download").status_code == 302          # 未ログインは、ログイン画面へ
login()
page = c.get("/backup")
assert page.status_code == 200 and "バックアップを保存" in page.get_data(as_text=True)

add_person("バックアップ前")
r = c.post("/backup/download")
assert r.status_code == 200 and r.mimetype == "application/zip"
data = r.data
with zipfile.ZipFile(io.BytesIO(data)) as zf:
    assert set(zf.namelist()) == {"data.sqlite", "backup-info.json"}

add_person("バックアップ後")
both = ["バックアップ前", "バックアップ後"]
assert names() == both

# 不正なファイルでは、現在のデータは変わらない
r = c.post("/backup/restore", data={"backup_file": (io.BytesIO(b"not a zip"), "x.zip")},
           content_type="multipart/form-data")
assert r.status_code == 302 and "/backup" in r.headers["Location"], r.headers.get("Location")
assert names() == both
assert not list(home.glob("data.sqlite.bak-*"))               # 失敗時は、自動保存も作らない

# 正しいバックアップで復元：バックアップ後の追加分が消える
r = c.post("/backup/restore", data={"backup_file": (io.BytesIO(data), "b.zip")},
           content_type="multipart/form-data")
assert r.status_code == 302 and "/auth/login" in r.headers["Location"], r.headers.get("Location")
assert names() == ["バックアップ前"]
assert len(list(home.glob("data.sqlite.bak-*"))) == 1         # 復元前の状態を残した
assert not (home / "data.sqlite.restoring").exists()
assert c.get("/backup").status_code == 302                    # 復元後は、ログインし直し
print("OK")

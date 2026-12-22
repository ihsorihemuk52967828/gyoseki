# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""復旧用の符号を、別プロセスで確認する（tests/test_recovery.py から実行）。"""
import re
import time

from werkzeug.security import check_password_hash

from app import bootstrap, create_app
from app.extensions import db
from app.models import AdminUser
from app.services import recovery as svc

app = create_app()
app.config["WTF_CSRF_ENABLED"] = False
c = app.test_client()
pw = "correct-horse-battery"
CODE = re.compile(r"[A-Z2-9]{4}(?:-[A-Z2-9]{4}){4}")


def text(r):
    return r.get_data(as_text=True)


def find_code(r):
    m = CODE.search(text(r))
    assert m, "符号が表示されていません"
    return m.group(0)


def row():
    with app.app_context():
        db.session.remove()
        u = AdminUser.query.filter_by(username="yamada").one()
        return u.user_id, u.password_hash, u.recovery_code_hash


def recover(username, code, password):
    return c.post("/recover", data=dict(username=username, code=code, password=password, password2=password))


# 初期設定の直後に、符号が表示される
r = c.post("/setup", data=dict(name="山田 太郎", username="yamada", password=pw, password2=pw))
assert r.status_code == 200 and "復旧用の符号" in text(r)
assert r.headers.get("Cache-Control") == "no-store"
code1 = find_code(r)
admin_id, pw_hash0, rc_hash0 = row()
assert rc_hash0 and code1 not in rc_hash0                     # 符号そのものは、保存しない

assert c.get("/recover").status_code == 200
new_pw = "another-long-password-1"

# 違う符号、存在しないユーザー：パスワードは変わらない（失敗2回）
assert "違います" in text(recover("yamada", "AAAA-AAAA-AAAA-AAAA-AAAA", new_pw))
assert "違います" in text(recover("nobody", code1, new_pw))
assert row()[1] == pw_hash0

# 符号が正しくても、弱いパスワードは断る（符号は有効なまま。失敗には数えない）
assert "12文字以上" in text(recover("yamada", code1, "short"))
assert row()[2] == rc_hash0

# 大文字小文字・ハイフン・空白の違いは、無視する。成功すると、新しい符号になり、失敗の回数は戻る
r = recover("yamada", code1.lower().replace("-", " "), new_pw)
assert r.status_code == 200 and "復旧用の符号" in text(r)
code2 = find_code(r)
assert code2 != code1
_, ph, rh = row()
assert check_password_hash(ph, new_pw) and rh != rc_hash0

# 古い符号は、もう使えない（失敗1回）
assert "違います" in text(recover("yamada", code1, "third-long-password-2"))
assert check_password_hash(row()[1], new_pw)

# 連続失敗の制限：あと4回失敗して、合計5回にする
for _ in range(4):
    recover("yamada", "BBBB-BBBB-BBBB-BBBB-BBBB", new_pw)
r = recover("yamada", code2, "fourth-long-password-3")
assert "操作できません" in text(r)
assert check_password_hash(row()[1], new_pw)                  # 正しい符号でも、制限中は変わらない
svc.reset_failures()
r = recover("yamada", code2, "fourth-long-password-3")
code3 = find_code(r)
assert check_password_hash(row()[1], "fourth-long-password-3")

# ログイン後に、符号を再発行する
assert c.get("/account/recovery").status_code == 302          # 未ログインは、ログイン画面へ
with c.session_transaction() as s:
    s["_user_id"] = str(admin_id)
    s["_fresh"] = True
    s["last_activity_at"] = time.time()
page = c.get("/account/recovery")
assert page.status_code == 200 and "発行済み" in text(page)
r = c.post("/account/recovery", data={"password": "wrong-password-xx"})
assert "違います" in text(r) and CODE.search(text(r)) is None
rc_before = row()[2]
r = c.post("/account/recovery", data={"password": "fourth-long-password-3"})
code4 = find_code(r)
rc_after = row()[2]
assert rc_after != rc_before
assert svc.check_code(rc_after, code4) and not svc.check_code(rc_after, code3)

# 古いデータベース（符号の列がない）が、起動時に更新される
with app.app_context():
    db.session.remove()
    db.engine.dispose()
    with db.engine.begin() as conn:
        conn.exec_driver_sql("ALTER TABLE admin_users DROP COLUMN recovery_code_hash")
        conn.exec_driver_sql("PRAGMA user_version = 1")
    bootstrap.initialize()
    with db.engine.connect() as conn:
        cols = {r[1] for r in conn.exec_driver_sql("PRAGMA table_info(admin_users)")}
        assert "recovery_code_hash" in cols
        assert conn.exec_driver_sql("PRAGMA user_version").scalar() == bootstrap.SCHEMA_VERSION
print("OK")

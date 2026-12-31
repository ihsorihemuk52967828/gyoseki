# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""利用者管理（研究室単位）と、研究者ごとのデータ分離のテスト。

実行: python -m unittest tests.test_multiuser -v
"""
import io
import os
import unittest

os.environ.setdefault("FLASK_SECRET_KEY", "test-secret-key")
os.environ.setdefault("DB_USER", "test")
os.environ.setdefault("DB_NAME", "test")

from flask import g
from openpyxl import load_workbook
from werkzeug.security import check_password_hash, generate_password_hash

from app import create_app
from app.extensions import db
from app.models import Achievement, AdminUser, AuditLog, Qualification, Researcher
from tests.test_public import NOW, TestConfig, _strip_mysql_defaults

PW = "test-pass-12345"


class Browser:
    """テスト用の利用者ごとのブラウザ。

    テストでは、アプリケーションコンテキストを開いたままにするため、Flask-Login が
    現在の利用者を g に覚えたままになる。本番は、リクエストごとに新しくなるので、
    ここでは、リクエストの前に消して、本番と同じ状態にする。
    """

    def __init__(self, app):
        self.client = app.test_client()

    def _fresh(self):
        g.pop("_login_user", None)

    def get(self, url, **kw):
        self._fresh()
        return self.client.get(url, **kw)

    def post(self, url, **kw):
        self._fresh()
        return self.client.post(url, **kw)


class MultiUserTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.ctx = self.app.app_context()
        self.ctx.push()
        _strip_mysql_defaults()
        db.create_all()

        self.ra = self.add_researcher("山田 太郎", public=1)
        self.rb = self.add_researcher("田中 花子", public=1)
        self.admin = self.add_user("admin", "admin", self.ra)
        self.tanaka = self.add_user("tanaka", "editor", self.rb)
        self.ach_a = self.add_achievement(self.ra, "Aさんの論文")
        self.ach_b = self.add_achievement(self.rb, "Bさんの論文")
        self.qual_a = self.add_qualification(self.ra, "Aさんの免許")
        self.qual_b = self.add_qualification(self.rb, "Bさんの免許")
        db.session.commit()

        self.client_a = self.login("admin")
        self.client_b = self.login("tanaka")

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    # --- 補助 ---------------------------------------------------------
    def add_researcher(self, name, public=0):
        r = Researcher(name_ja=name, is_active=1, is_public=public, created_at=NOW, updated_at=NOW)
        db.session.add(r)
        db.session.flush()
        return r

    def add_user(self, username, role, researcher, active=1):
        u = AdminUser(username=username, password_hash=generate_password_hash(PW), display_name=username,
                      role=role, is_active=active, researcher_id=researcher.researcher_id if researcher else None,
                      created_at=NOW, updated_at=NOW)
        db.session.add(u)
        db.session.flush()
        return u

    def add_achievement(self, researcher, title):
        a = Achievement(researcher_id=researcher.researcher_id, achievement_type="PAPER", title=title,
                        date_display="平成12年4月", is_public=1, display_order=1, created_at=NOW, updated_at=NOW)
        db.session.add(a)
        db.session.flush()
        return a

    def add_qualification(self, researcher, name):
        q = Qualification(researcher_id=researcher.researcher_id, qualification_name=name,
                          display_order=1, created_at=NOW, updated_at=NOW)
        db.session.add(q)
        db.session.flush()
        return q

    def login(self, username, password=PW):
        browser = Browser(self.app)
        response = browser.post("/auth/login", data={"username": username, "password": password})
        self.assertEqual(response.status_code, 302, username)
        return browser

    def text(self, response):
        return response.get_data(as_text=True)

    # --- 業績のデータ分離 ---------------------------------------------
    def test_achievement_list_shows_only_own(self):
        self.assertIn("Aさんの論文", self.text(self.client_a.get("/achievements")))
        self.assertNotIn("Bさんの論文", self.text(self.client_a.get("/achievements")))
        self.assertIn("Bさんの論文", self.text(self.client_b.get("/achievements")))
        self.assertNotIn("Aさんの論文", self.text(self.client_b.get("/achievements")))

    def test_other_users_achievement_is_not_found(self):
        b = self.ach_b.achievement_id
        # 管理者でも、他の利用者の業績は見えない・触れない
        self.assertEqual(self.client_a.get(f"/achievements/{b}").status_code, 404)
        self.assertEqual(self.client_a.get(f"/achievements/{b}/edit").status_code, 404)
        for action in ("public", "delete", "restore"):
            self.assertEqual(self.client_a.post(f"/achievements/{b}/{action}", data={"value": "0"}).status_code,
                             404, action)
        db.session.expire_all()
        self.assertIsNone(db.session.get(Achievement, b).deleted_at)

    def test_new_achievement_belongs_to_own_researcher(self):
        response = self.client_b.post("/achievements/new", data={"achievement_type": "PAPER", "title": "新しい論文"})
        self.assertEqual(response.status_code, 302)
        created = db.session.execute(db.select(Achievement).where(Achievement.title == "新しい論文")).scalar_one()
        self.assertEqual(created.researcher_id, self.rb.researcher_id)

    # --- 記録のデータ分離 ---------------------------------------------
    def test_records_are_separated(self):
        self.assertIn("Aさんの免許", self.text(self.client_a.get("/records/qualifications")))
        self.assertNotIn("Bさんの免許", self.text(self.client_a.get("/records/qualifications")))
        qb = self.qual_b.qualification_id
        self.assertEqual(self.client_a.get(f"/records/qualifications/{qb}/edit").status_code, 404)
        self.assertEqual(self.client_a.post(f"/records/qualifications/{qb}/delete").status_code, 404)
        self.assertEqual(self.client_a.post(f"/records/qualifications/{qb}/public", data={"value": "1"}).status_code, 404)
        db.session.expire_all()
        self.assertIsNone(db.session.get(Qualification, qb).deleted_at)

    def test_new_record_belongs_to_own_researcher(self):
        # 自分の記録の追加画面は開ける
        self.assertEqual(self.client_b.get("/records/qualifications/new").status_code, 200)

    # --- 研究者情報・出力・プレビュー -----------------------------------
    def test_profile_edits_only_own_researcher(self):
        from app.services.profile_edit import BASIC_FIELDS, PRIVATE_FIELDS, version_token
        from app.models import ResearcherPrivate

        db.session.expire_all()
        version = version_token(db.session.get(Researcher, self.rb.researcher_id),
                                db.session.get(ResearcherPrivate, self.rb.researcher_id))
        data = {f.name: "" for f in BASIC_FIELDS + PRIVATE_FIELDS}
        data.update(name_ja="田中 花子", name_en="TANAKA Hanako", profile_slug="tanaka-hanako", version=version)
        self.assertEqual(self.client_b.post("/profile", data=data).status_code, 302)
        db.session.expire_all()
        self.assertEqual(db.session.get(Researcher, self.rb.researcher_id).name_en, "TANAKA Hanako")
        self.assertIsNone(db.session.get(Researcher, self.ra.researcher_id).name_en)

    def test_profile_slug_must_be_unique(self):
        from app.services.profile_edit import BASIC_FIELDS, PRIVATE_FIELDS, version_token
        from app.models import ResearcherPrivate

        self.ra.profile_slug = "same-slug"
        db.session.commit()
        db.session.expire_all()
        version = version_token(db.session.get(Researcher, self.rb.researcher_id),
                                db.session.get(ResearcherPrivate, self.rb.researcher_id))
        data = {f.name: "" for f in BASIC_FIELDS + PRIVATE_FIELDS}
        data.update(name_ja="田中 花子", profile_slug="same-slug", version=version)
        self.assertEqual(self.client_b.post("/profile", data=data).status_code, 400)

    def test_export_contains_only_own_data(self):
        response = self.client_b.post("/exports/gyosekisho", data={"era": "wareki"})
        self.assertEqual(response.status_code, 200)
        ws = load_workbook(io.BytesIO(response.data)).active
        cells = [str(c.value) for row in ws.iter_rows() for c in row if c.value]
        self.assertTrue(any("Bさんの論文" in c for c in cells))
        self.assertFalse(any("Aさんの論文" in c for c in cells))
        self.assertTrue(any("田中" in c for c in cells))

    def test_preview_shows_only_own_researcher(self):
        self.assertIn("Aさんの論文", self.text(self.client_a.get("/publications?preview=1")))
        self.assertNotIn("Bさんの論文", self.text(self.client_a.get("/publications?preview=1")))
        self.assertIn("Bさんの論文", self.text(self.client_b.get("/publications?preview=1")))
        self.assertNotIn("Aさんの論文", self.text(self.client_b.get("/publications?preview=1")))

    def test_public_page_selects_researcher_by_slug(self):
        self.ra.profile_slug = "kume"
        self.rb.profile_slug = "tanaka"
        db.session.commit()
        anon = Browser(self.app)
        self.assertIn("Bさんの論文", self.text(anon.get("/embed/publications?researcher=tanaka")))
        self.assertNotIn("Aさんの論文", self.text(anon.get("/embed/publications?researcher=tanaka")))
        self.assertIn("Aさんの論文", self.text(anon.get("/embed/publications?researcher=kume")))

    def test_unlinked_user_with_several_researchers_sees_nothing(self):
        self.add_user("stray", "editor", None)
        db.session.commit()
        client = self.login("stray")
        self.assertEqual(client.get("/achievements").status_code, 404)

    # --- 利用者管理 -----------------------------------------------------
    def test_only_admin_can_manage_users(self):
        self.assertEqual(self.client_a.get("/admin/users").status_code, 200)
        self.assertEqual(self.client_b.get("/admin/users").status_code, 403)
        self.assertEqual(self.client_b.post("/admin/users/new", data={}).status_code, 403)
        self.assertEqual(self.client_b.post(f"/admin/users/{self.admin.user_id}/active", data={"value": "0"}).status_code, 403)

    def create_user_via_screen(self, **over):
        data = {"username": "suzuki", "display_name": "鈴木 一郎", "password": "initial-pass-1", "password_confirm": "initial-pass-1"}
        data.update(over)
        return self.client_a.post("/admin/users/new", data=data)

    def test_admin_creates_user_with_own_researcher(self):
        response = self.create_user_via_screen()
        self.assertEqual(response.status_code, 302)
        user = db.session.execute(db.select(AdminUser).where(AdminUser.username == "suzuki")).scalar_one()
        self.assertEqual(user.role, "editor")
        self.assertEqual(user.must_change_password, 1)
        researcher = db.session.get(Researcher, user.researcher_id)
        self.assertEqual(researcher.name_ja, "鈴木 一郎")
        self.assertNotIn(user.researcher_id, (self.ra.researcher_id, self.rb.researcher_id))
        logs = AuditLog.query.filter_by(table_name="admin_users", action="create").all()
        self.assertEqual(len(logs), 1)
        self.assertNotIn("initial-pass-1", logs[0].new_values or "")      # パスワードは残さない

    def test_new_user_validation(self):
        for over, label in (({"username": "a b"}, "ユーザー名"), ({"username": "tanaka"}, "重複"),
                            ({"display_name": ""}, "氏名"), ({"password": "short", "password_confirm": "short"}, "短い"),
                            ({"password_confirm": "different-pass-1"}, "不一致")):
            self.assertEqual(self.create_user_via_screen(**over).status_code, 400, label)
        self.assertEqual(db.session.execute(db.select(db.func.count()).select_from(AdminUser)).scalar_one(), 2)

    def test_new_user_must_change_password_first(self):
        self.create_user_via_screen()
        client = self.login("suzuki", "initial-pass-1")
        response = client.get("/achievements")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/account/password", response.headers["Location"])
        self.assertEqual(client.get("/account/password").status_code, 200)

        # 弱い・誤ったパスワードは受け付けない
        bad = client.post("/account/password", data={"current": "wrong", "new": "new-secret-pass-9", "confirm": "new-secret-pass-9"})
        self.assertEqual(bad.status_code, 400)
        weak = client.post("/account/password", data={"current": "initial-pass-1", "new": "short", "confirm": "short"})
        self.assertEqual(weak.status_code, 400)
        same = client.post("/account/password", data={"current": "initial-pass-1", "new": "initial-pass-1", "confirm": "initial-pass-1"})
        self.assertEqual(same.status_code, 400)

        ok = client.post("/account/password", data={"current": "initial-pass-1", "new": "new-secret-pass-9", "confirm": "new-secret-pass-9"})
        self.assertEqual(ok.status_code, 302)
        self.assertEqual(client.get("/achievements").status_code, 200)         # 変更後は、通常どおり使える
        user = db.session.execute(db.select(AdminUser).where(AdminUser.username == "suzuki")).scalar_one()
        db.session.refresh(user)
        self.assertEqual(user.must_change_password, 0)
        self.assertTrue(check_password_hash(user.password_hash, "new-secret-pass-9"))

    def test_new_user_cannot_see_others_data(self):
        self.create_user_via_screen()
        client = self.login("suzuki", "initial-pass-1")
        client.post("/account/password", data={"current": "initial-pass-1", "new": "new-secret-pass-9", "confirm": "new-secret-pass-9"})
        body = self.text(client.get("/achievements"))
        self.assertNotIn("Aさんの論文", body)
        self.assertNotIn("Bさんの論文", body)
        self.assertEqual(client.get(f"/achievements/{self.ach_a.achievement_id}").status_code, 404)

    def test_suspend_and_resume_keep_data(self):
        uid = self.tanaka.user_id
        self.assertEqual(self.client_a.post(f"/admin/users/{uid}/active", data={"value": "0"}).status_code, 302)
        db.session.expire_all()
        self.assertEqual(db.session.get(AdminUser, uid).is_active, 0)
        # 停止中はログインできない。データは残る
        denied = Browser(self.app).post("/auth/login", data={"username": "tanaka", "password": PW})
        self.assertEqual(denied.status_code, 401)
        self.assertIsNone(db.session.get(Researcher, self.rb.researcher_id).deleted_at)
        self.assertEqual(db.session.execute(db.select(db.func.count()).select_from(Achievement)
                                            .where(Achievement.researcher_id == self.rb.researcher_id)).scalar_one(), 1)
        # 再開すると、元のデータを使える
        self.client_a.post(f"/admin/users/{uid}/active", data={"value": "1"})
        client = self.login("tanaka")
        self.assertIn("Bさんの論文", self.text(client.get("/achievements")))

    def test_admin_cannot_suspend_self(self):
        self.client_a.post(f"/admin/users/{self.admin.user_id}/active", data={"value": "0"})
        db.session.expire_all()
        self.assertEqual(db.session.get(AdminUser, self.admin.user_id).is_active, 1)

    def test_admin_resets_password(self):
        response = self.client_a.post(f"/admin/users/{self.tanaka.user_id}/password",
                                      data={"new": "reset-pass-12345", "confirm": "reset-pass-12345"})
        self.assertEqual(response.status_code, 302)
        client = self.login("tanaka", "reset-pass-12345")
        self.assertIn("/account/password", client.get("/achievements").headers["Location"])
        weak = self.client_a.post(f"/admin/users/{self.tanaka.user_id}/password", data={"new": "x", "confirm": "x"})
        self.assertEqual(weak.status_code, 400)


if __name__ == "__main__":
    unittest.main()

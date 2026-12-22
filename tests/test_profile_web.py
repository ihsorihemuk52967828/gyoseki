# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""研究者情報の編集画面（/profile）のテスト。

実行: python -m unittest tests.test_profile_web -v
"""
import datetime
import os
import unittest

os.environ.setdefault("FLASK_SECRET_KEY", "test-secret-key")
os.environ.setdefault("DB_USER", "test")
os.environ.setdefault("DB_NAME", "test")

from werkzeug.security import generate_password_hash

from app import create_app
from app.extensions import db
from app.models import AdminUser, Researcher
from app.models.admin import AuditLog
from app.models.private import ResearcherPrivate
from app.services.profile_edit import BASIC_FIELDS, PRIVATE_FIELDS, version_token
from tests.test_public import NOW, TestConfig, _strip_mysql_defaults

SECRET_ADDRESS = "テスト市テスト町9-9-9"


class ProfileWebTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.ctx = self.app.app_context()
        self.ctx.push()
        _strip_mysql_defaults()
        db.create_all()
        researcher = Researcher(name_ja="山田 太郎", is_active=1, is_public=0, created_at=NOW, updated_at=NOW)
        db.session.add(researcher)
        db.session.add(AdminUser(
            username="admin", password_hash=generate_password_hash("test-pass-123"),
            display_name="管理者", role="admin", is_active=1, created_at=NOW, updated_at=NOW,
        ))
        db.session.commit()
        self.rid = researcher.researcher_id
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def login(self):
        response = self.client.post("/auth/login", data={"username": "admin", "password": "test-pass-123"})
        self.assertEqual(response.status_code, 302)

    def version(self):
        db.session.expire_all()
        researcher = db.session.get(Researcher, self.rid)
        return version_token(researcher, db.session.get(ResearcherPrivate, self.rid))

    def form(self, **over):
        data = {f.name: "" for f in BASIC_FIELDS + PRIVATE_FIELDS}
        data.update(name_ja="山田 太郎", version=self.version())
        data.update(over)
        return data

    def reload(self):
        db.session.expire_all()
        return db.session.get(Researcher, self.rid), db.session.get(ResearcherPrivate, self.rid)

    def test_requires_login(self):
        self.assertEqual(self.client.get("/profile").status_code, 302)
        self.assertEqual(self.client.post("/profile", data={}).status_code, 302)

    def test_get(self):
        self.login()
        response = self.client.get("/profile")
        self.assertEqual(response.status_code, 200)
        text = response.get_data(as_text=True)
        self.assertIn("研究者情報", text)
        self.assertIn("山田 太郎", text)

    def test_save_creates_private_and_logs_names_only(self):
        self.login()
        response = self.client.post("/profile", data=self.form(
            name_en="YAMADA Taro", gender="男", birth_date="1960-05-16",
            address=SECRET_ADDRESS, nickname="通称", is_public="1"))
        self.assertEqual(response.status_code, 302)
        researcher, private = self.reload()
        self.assertEqual(researcher.name_en, "YAMADA Taro")
        self.assertEqual(researcher.is_public, 1)
        self.assertEqual(private.gender, "男")
        self.assertEqual(private.birth_date, datetime.date(1960, 5, 16))
        self.assertEqual(private.address, SECRET_ADDRESS)
        logs = AuditLog.query.filter_by(action="update").all()
        self.assertEqual(len(logs), 1)
        self.assertIn("address", logs[0].new_values)            # 項目名は残す
        self.assertNotIn(SECRET_ADDRESS, logs[0].new_values)    # 値は残さない

    def test_no_change_is_not_logged(self):
        self.login()
        response = self.client.post("/profile", data=self.form())
        self.assertEqual(response.status_code, 302)
        self.assertEqual(AuditLog.query.filter_by(action="update").count(), 0)

    def test_invalid_input_is_rejected(self):
        self.login()
        for over in ({"email_private": "abc"}, {"name_ja": ""}, {"birth_date": "2999-01-01"}):
            response = self.client.post("/profile", data=self.form(**over))
            self.assertEqual(response.status_code, 400, over)
        researcher, private = self.reload()
        self.assertIsNone(private)
        self.assertEqual(researcher.name_ja, "山田 太郎")

    def test_conflict_is_rejected(self):
        self.login()
        data = self.form(name_en="X")
        data["version"] = "古い印"
        response = self.client.post("/profile", data=data)
        self.assertEqual(response.status_code, 409)
        researcher, _ = self.reload()
        self.assertIsNone(researcher.name_en)


if __name__ == "__main__":
    unittest.main()

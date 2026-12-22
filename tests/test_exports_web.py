# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""画面からのExcel出力（/exports）のテスト。

実行: python -m unittest tests.test_exports_web -v
"""
import io
import os
import unittest
from unittest import mock

os.environ.setdefault("FLASK_SECRET_KEY", "test-secret-key")
os.environ.setdefault("DB_USER", "test")
os.environ.setdefault("DB_NAME", "test")

from openpyxl import load_workbook
from werkzeug.security import generate_password_hash

from app import create_app
from app.extensions import db
from app.models import AdminUser, Researcher
from app.models.admin import AuditLog
from tests.test_public import NOW, TestConfig, _strip_mysql_defaults


class ExportsWebTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.ctx = self.app.app_context()
        self.ctx.push()
        _strip_mysql_defaults()
        db.create_all()
        db.session.add(Researcher(name_ja="山田 太郎", name_kana="ヤマダ タロウ", is_active=1, is_public=0,
                                  created_at=NOW, updated_at=NOW))
        self.user = AdminUser(
            username="admin", password_hash=generate_password_hash("test-pass-123"),
            display_name="管理者", role="admin", is_active=1, created_at=NOW, updated_at=NOW,
        )
        db.session.add(self.user)
        db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def login(self):
        response = self.client.post("/auth/login", data={"username": "admin", "password": "test-pass-123"})
        self.assertEqual(response.status_code, 302)

    def _cells(self, response):
        ws = load_workbook(io.BytesIO(response.data)).active
        return [c.value for row in ws.iter_rows() for c in row if c.value not in (None, "")]

    def test_requires_login(self):
        self.assertEqual(self.client.get("/exports").status_code, 302)
        self.assertEqual(self.client.post("/exports/gyosekisho", data={"era": "wareki"}).status_code, 302)

    def test_index(self):
        self.login()
        response = self.client.get("/exports")
        self.assertEqual(response.status_code, 200)
        self.assertIn("教育研究業績書", response.get_data(as_text=True))
        self.assertIn("履歴書", response.get_data(as_text=True))

    def test_download_gyosekisho(self):
        self.login()
        response = self.client.post("/exports/gyosekisho", data={"era": "seireki"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("spreadsheetml", response.mimetype)
        self.assertIn("教育研究業績書", self._cells(response))

    def test_download_rirekisho_with_inputs_and_audit(self):
        self.login()
        with mock.patch("app.services.export_rirekisho.INCLUDE_WAYO_PAGE", True):
            response = self.client.post("/exports/rirekisho", data={
                "era": "seireki", "gender": "男", "health": "秘密の健康状態", "nickname": "通称"})
        self.assertEqual(response.status_code, 200)
        cells = self._cells(response)
        self.assertIn("男", cells)
        self.assertIn("秘密の健康状態", cells)
        logs = AuditLog.query.filter_by(action="export").all()
        self.assertEqual(len(logs), 1)
        self.assertNotIn("秘密の健康状態", logs[0].new_values or "")   # 入力値は監査ログに残さない

    def test_rirekisho_default_has_no_wayo_page(self):
        self.login()
        response = self.client.post("/exports/rirekisho", data={
            "era": "seireki", "gender": "男", "health": "秘密の健康状態", "nickname": "通称"})
        self.assertEqual(response.status_code, 200)
        cells = self._cells(response)
        self.assertIn("男", cells)                        # 性別は1ページ目の様式にある
        self.assertNotIn("秘密の健康状態", cells)          # 独自ページは出力しない
        self.assertFalse(any("以下" in str(c) and "独自" in str(c) for c in cells))

    def test_form_labels_hidden_by_default(self):
        self.login()
        for kind in ("gyosekisho", "rirekisho"):
            response = self.client.post(f"/exports/{kind}", data={"era": "seireki"})
            cells = self._cells(response)
            self.assertFalse(any("別記様式" in str(c) or "日本産業規格" in str(c) for c in cells), kind)

    def test_form_labels_can_be_enabled(self):
        self.login()
        for kind in ("gyosekisho", "rirekisho"):
            with mock.patch(f"app.services.export_{kind}.PRINT_FORM_LABELS", True):
                response = self.client.post(f"/exports/{kind}", data={"era": "seireki"})
            cells = self._cells(response)
            self.assertTrue(any("別記様式第４号" in str(c) for c in cells), kind)

    def test_invalid_era_is_rejected(self):
        self.login()
        self.assertEqual(self.client.post("/exports/gyosekisho", data={"era": "x"}).status_code, 400)
        self.assertEqual(self.client.post("/exports/rirekisho", data={}).status_code, 400)

    def test_too_long_input_is_rejected(self):
        self.login()
        response = self.client.post("/exports/rirekisho", data={"era": "wareki", "gender": "あ" * 21})
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()

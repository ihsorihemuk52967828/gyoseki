# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""公開専用サービス（PublicConfig / run_public.py）のテスト。

実行: python -m unittest tests.test_public_only -v
"""
import os
import subprocess
import sys
import unittest

os.environ.setdefault("FLASK_SECRET_KEY", "test-secret-key")
os.environ.setdefault("DB_USER", "test")
os.environ.setdefault("DB_NAME", "test")

from sqlalchemy.pool import StaticPool

from app import create_app
from app.config import PublicConfig
from app.extensions import db
from tests.test_public import NOW, _strip_mysql_defaults  # noqa: F401（MySQL型のSQLite対応も読み込む）
from app.models import Achievement, AchievementDetail, Researcher


class PublicOnlyConfig(PublicConfig):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_ENGINE_OPTIONS = {
        "poolclass": StaticPool,
        "connect_args": {"check_same_thread": False},
    }
    PUBLIC_ALLOWED_CLIENT_IPS = ["192.0.2.21", "127.0.0.1"]


class PublicOnlyTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app(PublicOnlyConfig)
        self.ctx = self.app.app_context()
        self.ctx.push()
        _strip_mysql_defaults()
        db.create_all()

        researcher = Researcher(name_ja="山田 太郎", is_active=1, is_public=1,
                                created_at=NOW, updated_at=NOW)
        db.session.add(researcher)
        db.session.flush()
        achievement = Achievement(
            researcher_id=researcher.researcher_id, achievement_type="PAPER",
            title="公開論文", date_display="平成12年4月", is_public=1,
            display_order=0, created_at=NOW, updated_at=NOW,
        )
        db.session.add(achievement)
        db.session.flush()
        db.session.add(AchievementDetail(achievement_id=achievement.achievement_id))
        db.session.commit()

        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def get(self, url, ip="192.0.2.21", **kwargs):
        return self.client.get(url, environ_base={"REMOTE_ADDR": ip}, **kwargs)

    def test_public_paths_work_for_allowed_client(self):
        for url in ("/publications", "/api/v1/publications", "/embed/publications"):
            self.assertEqual(self.get(url).status_code, 200, url)
        self.assertEqual(self.get("/healthz").status_code, 200)

    def test_other_clients_are_rejected(self):
        for ip in ("192.0.2.99", "10.0.0.5", "8.8.8.8"):
            for url in ("/publications", "/api/v1/publications", "/healthz"):
                self.assertEqual(self.get(url, ip=ip).status_code, 403, (ip, url))

    def test_admin_and_diagnostic_paths_do_not_exist(self):
        for url in ("/", "/achievements", "/auth/login", "/health/db"):
            self.assertEqual(self.get(url).status_code, 404, url)
        response = self.client.post("/auth/login", data={"username": "a", "password": "b"},
                                    environ_base={"REMOTE_ADDR": "192.0.2.21"})
        self.assertEqual(response.status_code, 404)

    def test_preview_is_not_available(self):
        html = self.get("/publications?preview=1").get_data(as_text=True)
        self.assertNotIn("プレビュー", html)

    def test_cidr_entries_are_supported(self):
        class CidrConfig(PublicOnlyConfig):
            PUBLIC_ALLOWED_CLIENT_IPS = ["192.0.2.0/24"]

        app = create_app(CidrConfig)
        client = app.test_client()
        ok = client.get("/healthz", environ_base={"REMOTE_ADDR": "192.0.2.77"})
        ng = client.get("/healthz", environ_base={"REMOTE_ADDR": "198.51.100.1"})
        self.assertEqual((ok.status_code, ng.status_code), (200, 403))

    def test_works_in_a_fresh_process(self):
        # 起動直後のプロセスでも、公開ページが500にならないこと。
        # （同一プロセス内のテストは、Flask-Loginの状態が前のテストから残って不具合を隠す）
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        result = subprocess.run(
            [sys.executable, "-m", "tests.fresh_process_check"],
            cwd=root, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_empty_allow_list_refuses_to_start(self):
        class EmptyConfig(PublicOnlyConfig):
            PUBLIC_ALLOWED_CLIENT_IPS = []

        with self.assertRaises(RuntimeError):
            create_app(EmptyConfig)


if __name__ == "__main__":
    unittest.main()

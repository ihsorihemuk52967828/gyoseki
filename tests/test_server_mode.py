# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""サーバー運用（MariaDB 版）の接続元制限と、スキーマ照合のテスト。

実行: python -m unittest tests.test_server_mode -v
"""
import os
import unittest

os.environ.setdefault("FLASK_SECRET_KEY", "test-secret-key")
os.environ.setdefault("DB_USER", "test")
os.environ.setdefault("DB_NAME", "test")

from sqlalchemy.pool import StaticPool

from app import create_app, bootstrap
from app.config import Config
from app.extensions import db
from tests.test_public import _strip_mysql_defaults


class ServerConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_ENGINE_OPTIONS = {
        "poolclass": StaticPool,
        "connect_args": {"check_same_thread": False},
    }
    STANDALONE = False
    ALLOWED_CLIENT_IPS = []


class AllowlistConfig(ServerConfig):
    ALLOWED_CLIENT_IPS = ["127.0.0.1"]


class AllowlistCidrConfig(ServerConfig):
    ALLOWED_CLIENT_IPS = ["192.0.2.0/24"]


class ServerModeTest(unittest.TestCase):
    def make_client(self, config_class):
        app = create_app(config_class)
        ctx = app.app_context()
        ctx.push()
        _strip_mysql_defaults()
        db.create_all()
        self.addCleanup(self._teardown, ctx)
        return app.test_client()

    def _teardown(self, ctx):
        db.session.remove()
        db.drop_all()
        ctx.pop()

    def test_no_allowlist_means_no_restriction(self):
        client = self.make_client(ServerConfig)
        response = client.get("/auth/login", environ_base={"REMOTE_ADDR": "192.0.2.5"})
        self.assertEqual(response.status_code, 200)
        response = client.get("/healthz", environ_base={"REMOTE_ADDR": "192.0.2.5"})
        self.assertEqual(response.status_code, 200)

    def test_allowlist_accepts_listed_and_rejects_others(self):
        client = self.make_client(AllowlistConfig)
        ok = client.get("/auth/login", environ_base={"REMOTE_ADDR": "127.0.0.1"})
        self.assertEqual(ok.status_code, 200)
        for ip in ("192.0.2.5", "10.0.0.5"):
            for url in ("/auth/login", "/healthz", "/health/db"):
                response = client.get(url, environ_base={"REMOTE_ADDR": ip})
                self.assertEqual(response.status_code, 403, (ip, url))

    def test_allowlist_supports_cidr(self):
        client = self.make_client(AllowlistCidrConfig)
        ok = client.get("/healthz", environ_base={"REMOTE_ADDR": "192.0.2.77"})
        ng = client.get("/healthz", environ_base={"REMOTE_ADDR": "198.51.100.1"})
        self.assertEqual((ok.status_code, ng.status_code), (200, 403))


class SchemaDiffTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app(ServerConfig)
        self.ctx = self.app.app_context()
        self.ctx.push()
        _strip_mysql_defaults()
        db.create_all()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def test_in_sync_after_create_all(self):
        self.assertEqual(bootstrap.schema_diffs(), [])

    def test_missing_table_is_reported_and_added(self):
        with db.engine.begin() as conn:
            conn.exec_driver_sql("DROP TABLE achievement_authors")
        diffs = bootstrap.schema_diffs()
        self.assertIn(("achievement_authors", None), diffs)
        bootstrap.apply_schema_diffs(diffs)
        self.assertEqual(bootstrap.schema_diffs(), [])

    def test_missing_column_is_reported_and_added(self):
        with db.engine.begin() as conn:
            conn.exec_driver_sql(
                "ALTER TABLE admin_users RENAME COLUMN recovery_code_hash TO recovery_code_hash_old"
            )
        diffs = bootstrap.schema_diffs()
        self.assertIn(("admin_users", "recovery_code_hash"), diffs)
        bootstrap.apply_schema_diffs(diffs)
        self.assertNotIn(("admin_users", "recovery_code_hash"), bootstrap.schema_diffs())


if __name__ == "__main__":
    unittest.main()

# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""公開ページ（/publications, /api/v1/publications, /embed/publications）のテスト。

実行: python -m unittest tests.test_public -v
SQLite のメモリDBを使うため、MariaDBには接続しない。
"""
import json
import os
import unittest
from datetime import datetime

os.environ.setdefault("FLASK_SECRET_KEY", "test-secret-key")
os.environ.setdefault("DB_USER", "test")
os.environ.setdefault("DB_NAME", "test")

from sqlalchemy.dialects.mysql import BIGINT, LONGTEXT, TINYINT
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.pool import StaticPool
from werkzeug.security import generate_password_hash

from app import create_app
from app.config import Config
from app.extensions import db
from app.models import (
    Achievement,
    AchievementAuthor,
    AchievementCategory,
    AchievementDetail,
    AdminUser,
    Person,
    Researcher,
)
from app.services.wareki import parse_display_date

NOW = datetime(2026, 11, 17, 9, 0, 0)


# MySQL固有の型を、テスト用のSQLiteで扱えるようにする（本番DDLには影響しない）
@compiles(TINYINT, "sqlite")
def _tinyint_sqlite(element, compiler, **kw):
    return "INTEGER"


@compiles(BIGINT, "sqlite")
def _bigint_sqlite(element, compiler, **kw):
    return "INTEGER"  # SQLiteは INTEGER PRIMARY KEY のみ自動採番される


@compiles(LONGTEXT, "sqlite")
def _longtext_sqlite(element, compiler, **kw):
    return "TEXT"


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_ENGINE_OPTIONS = {
        "poolclass": StaticPool,
        "connect_args": {"check_same_thread": False},
    }
    SESSION_COOKIE_SECURE = False
    WTF_CSRF_ENABLED = False
    PUBLIC_API_ALLOWED_ORIGINS = ["https://wp.example.org"]


def _strip_mysql_defaults():
    # SQLiteでは current_timestamp() の既定値が使えないため、テスト時のみ外す
    for table in db.metadata.tables.values():
        for column in table.columns:
            default = column.server_default
            if default is not None and "current_timestamp" in str(default.arg):
                column.server_default = None


class PublicPagesTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.ctx = self.app.app_context()
        self.ctx.push()
        _strip_mysql_defaults()
        db.create_all()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    # --- 補助 ---------------------------------------------------------
    def add_researcher(self, public=1, name="山田太郎"):
        r = Researcher(
            name_ja=name,
            is_active=1,
            is_public=public,
            affiliation="テスト大学",
            created_at=NOW,
            updated_at=NOW,
        )
        db.session.add(r)
        db.session.flush()
        return r

    def add_achievement(self, researcher, title, *, type_="学術論文", public=1,
                        date="平成12年4月", deleted=False, journal=None,
                        remarks=None, authors=("山田太郎",), contribution=None,
                        order=0):
        a = Achievement(
            researcher_id=researcher.researcher_id,
            achievement_type=type_,
            title=title,
            date_display=date,
            is_public=public,
            display_order=order,
            created_at=NOW,
            updated_at=NOW,
            deleted_at=NOW if deleted else None,
        )
        db.session.add(a)
        db.session.flush()
        db.session.add(
            AchievementDetail(
                achievement_id=a.achievement_id,
                journal_name=journal,
                remarks=remarks,
            )
        )
        for index, name in enumerate(authors, start=1):
            person = Person(name_ja=name, created_at=NOW, updated_at=NOW)
            db.session.add(person)
            db.session.flush()
            db.session.add(
                AchievementAuthor(
                    achievement_id=a.achievement_id,
                    person_id=person.person_id,
                    author_name_display=name,
                    author_order=index,
                    contribution=contribution if name == "山田太郎" else None,
                )
            )
        db.session.commit()
        return a

    def get_json(self, url="/api/v1/publications", **kwargs):
        response = self.client.get(url, **kwargs)
        return response, json.loads(response.data) if response.status_code == 200 else None

    # --- 公開条件 -----------------------------------------------------
    def test_404_when_no_public_researcher(self):
        r = self.add_researcher(public=0)
        self.add_achievement(r, "公開論文")
        for url in ("/publications", "/api/v1/publications", "/embed/publications"):
            self.assertEqual(self.client.get(url).status_code, 404, url)

    def test_only_public_items_are_exposed_in_all_three_formats(self):
        r = self.add_researcher()
        self.add_achievement(r, "公開論文A")
        self.add_achievement(r, "非公開論文B", public=0)
        self.add_achievement(r, "削除済みC", deleted=True)

        _, data = self.get_json()
        self.assertEqual([i["title"] for i in data["items"]], ["公開論文A"])

        for url in ("/publications", "/embed/publications"):
            html = self.client.get(url).get_data(as_text=True)
            self.assertIn("公開論文A", html)
            self.assertNotIn("非公開論文B", html)
            self.assertNotIn("削除済みC", html)

    def test_private_researcher_data_is_not_mixed_in(self):
        pub = self.add_researcher(public=1, name="公開者")
        priv = self.add_researcher(public=0, name="非公開者")
        self.add_achievement(pub, "公開者の論文", authors=("公開者",))
        self.add_achievement(priv, "非公開者の論文", authors=("非公開者",))
        _, data = self.get_json()
        self.assertEqual([i["title"] for i in data["items"]], ["公開者の論文"])

    def test_internal_fields_are_not_leaked(self):
        r = self.add_researcher()
        self.add_achievement(r, "論文", contribution="第3章を担当した。", remarks="内部メモXYZ",
                             journal="雑誌")
        response, _ = self.get_json()
        body = response.get_data(as_text=True)
        self.assertNotIn("第3章を担当", body)
        self.assertNotIn("内部メモXYZ", body)
        self.assertNotIn("is_public", body)
        self.assertNotIn("search_text", body)

    # --- 絞り込み・並び順 ---------------------------------------------
    def test_type_filter_accepts_codes_and_maps_legacy_names(self):
        r = self.add_researcher()
        self.add_achievement(r, "論文", type_="学術論文")
        self.add_achievement(r, "著書", type_="BOOK")
        self.add_achievement(r, "出版物", type_="出版物")

        _, data = self.get_json(query_string={"type": "PAPER"})
        self.assertEqual([i["title"] for i in data["items"]], ["論文"])
        _, data = self.get_json(query_string={"type": "BOOK"})
        self.assertEqual([i["title"] for i in data["items"]], ["著書"])
        _, data = self.get_json(query_string={"type": "PUBLICATION"})
        self.assertEqual([i["title"] for i in data["items"]], ["出版物"])
        # 不正な種別は無視して全件を返す
        _, data = self.get_json(query_string={"type": "'; DROP TABLE x;--"})
        self.assertEqual(data["count"], 3)

    def test_year_filter_and_sort_use_wareki_display_dates(self):
        r = self.add_researcher()
        self.add_achievement(r, "昭和63年", date="昭和63年1月")   # 1988
        self.add_achievement(r, "平成12年", date="平成12年4月")   # 2000
        self.add_achievement(r, "令和5年", date="令和5年3月")     # 2023
        self.add_achievement(r, "日付不明", date=None)

        _, data = self.get_json()
        self.assertEqual([i["title"] for i in data["items"]],
                         ["令和5年", "平成12年", "昭和63年", "日付不明"])
        _, data = self.get_json(query_string={"order": "asc"})
        self.assertEqual([i["title"] for i in data["items"]],
                         ["昭和63年", "平成12年", "令和5年", "日付不明"])
        _, data = self.get_json(query_string={"year_from": "1995", "year_to": "2010"})
        self.assertEqual([i["title"] for i in data["items"]], ["平成12年"])

    def test_keyword_search_matches_title_and_authors(self):
        r = self.add_researcher()
        self.add_achievement(r, "教授ストラテジー論の展開", authors=("山田太郎", "佐藤花子"))
        self.add_achievement(r, "別の論文")
        _, data = self.get_json(query_string={"q": "ストラテジー"})
        self.assertEqual(data["count"], 1)
        _, data = self.get_json(query_string={"q": "佐藤"})
        self.assertEqual(data["count"], 1)

    # --- 整形 ---------------------------------------------------------
    def test_citation_and_fallback_to_original_text(self):
        r = self.add_researcher()
        self.add_achievement(r, "構造化の研究", journal="教授学習心理学研究",
                             authors=("山田太郎", "共著者"))
        self.add_achievement(r, "書誌なし", remarks="原記載の\nそのままの文")
        _, data = self.get_json()
        by_title = {i["title"]: i for i in data["items"]}
        self.assertIn("山田太郎，共著者（平成12年4月）構造化の研究，教授学習心理学研究", by_title["構造化の研究"]["citation"])
        self.assertEqual(by_title["書誌なし"]["source_fallback"], "原記載の そのままの文")
        self.assertTrue(by_title["構造化の研究"]["authors"][0]["is_self"])
        self.assertFalse(by_title["構造化の研究"]["authors"][1]["is_self"])

    def test_self_author_matches_despite_spacing(self):
        r = self.add_researcher(name="山田 太郎")  # 研究者名は空白あり、著者表記は空白なし
        self.add_achievement(r, "論文", authors=("山田太郎", "他者"))
        _, data = self.get_json()
        flags = [a["is_self"] for a in data["items"][0]["authors"]]
        self.assertEqual(flags, [True, False])

    def test_html_is_escaped(self):
        r = self.add_researcher()
        self.add_achievement(r, "<script>alert(1)</script>", journal="<img src=x onerror=1>")
        for url in ("/publications", "/embed/publications"):
            html = self.client.get(url).get_data(as_text=True)
            self.assertNotIn("<script>alert(1)</script>", html)
            self.assertNotIn("<img src=x", html)
            self.assertIn("&lt;script&gt;", html)

    def test_embed_html_is_compact_and_keeps_fullwidth_spaces(self):
        r = self.add_researcher()
        self.add_achievement(r, "題名　全角空白あり", journal="雑誌　名", authors=("山田太郎", "他者"))
        html = self.client.get("/embed/publications?nostyle=1").get_data(as_text=True)
        # 改行・タブ・連続空白がない（埋め込み先で空行や字下げにならない）
        self.assertNotIn("\n", html)
        self.assertNotIn("\t", html)
        self.assertNotIn("  ", html)
        # 本文中の全角空白は保たれる
        self.assertIn("題名　全角空白あり", html)
        self.assertIn("雑誌　名", html)

    def test_embed_is_a_fragment_and_nostyle_works(self):
        r = self.add_researcher()
        self.add_achievement(r, "論文")
        html = self.client.get("/embed/publications").get_data(as_text=True)
        self.assertNotIn("<html", html)
        self.assertIn("<style>", html)
        html = self.client.get("/embed/publications?nostyle=1").get_data(as_text=True)
        self.assertNotIn("<style>", html)

    # --- プレビューとヘッダ -------------------------------------------
    def test_preview_requires_login(self):
        r = self.add_researcher(public=0)
        self.add_achievement(r, "非公開論文", public=0)
        # 未ログインの ?preview=1 は通常の公開ページと同じ扱い（404）
        self.assertEqual(self.client.get("/publications?preview=1").status_code, 404)

        user = AdminUser(username="admin",
                         password_hash=generate_password_hash("test-pass-123"),
                         display_name="管理者",
                         role="admin", is_active=1, created_at=NOW, updated_at=NOW)
        db.session.add(user)
        db.session.commit()
        login = self.client.post(
            "/auth/login", data={"username": "admin", "password": "test-pass-123"}
        )
        self.assertEqual(login.status_code, 302)

        response = self.client.get("/publications?preview=1")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("非公開論文", html)
        self.assertIn("プレビュー", html)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertIn("noindex", response.headers["X-Robots-Tag"])
        # APIと埋め込みはログイン済みでも非公開を出さない
        self.assertEqual(self.client.get("/api/v1/publications?preview=1").status_code, 404)

    def test_cache_and_cors_headers(self):
        r = self.add_researcher()
        self.add_achievement(r, "論文")
        response = self.client.get("/publications")
        self.assertEqual(response.headers["Cache-Control"], "public, max-age=300")

        response = self.client.get("/api/v1/publications", headers={"Origin": "https://wp.example.org"})
        self.assertEqual(response.headers["Access-Control-Allow-Origin"], "https://wp.example.org")
        response = self.client.get("/api/v1/publications", headers={"Origin": "https://evil.example"})
        self.assertNotIn("Access-Control-Allow-Origin", response.headers)

    def test_admin_pages_still_require_login(self):
        self.assertEqual(self.client.get("/").status_code, 302)
        self.assertEqual(self.client.get("/achievements").status_code, 302)


class WarekiTest(unittest.TestCase):
    def test_parse(self):
        cases = {
            "平成11年4月": (1999, 4),
            "昭和63年12月": (1988, 12),
            "平成元年3月": (1989, 3),
            "令和元年5月": (2019, 5),
            "平成７年～平成９年": (1995, None),      # 全角数字・期間は開始側
            "平成２年１１月": (1990, 11),
            "平成12年4月〜現在に至る": (2000, 4),
            "2005年3月": (2005, 3),
            "令和8年3月31日": (2026, 3),
            "大正15年": (1926, None),
            "": None,
            None: None,
            "不明": None,
        }
        for text, expected in cases.items():
            self.assertEqual(parse_display_date(text), expected, text)


if __name__ == "__main__":
    unittest.main()

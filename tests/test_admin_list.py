# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""管理画面の業績一覧（/achievements）のテスト。

実行: python -m unittest tests.test_admin_list -v
"""
import os
import unittest

os.environ.setdefault("FLASK_SECRET_KEY", "test-secret-key")
os.environ.setdefault("DB_USER", "test")
os.environ.setdefault("DB_NAME", "test")

from werkzeug.security import generate_password_hash

from app import create_app
from app.extensions import db
from app.models import (
    Achievement,
    AchievementAuthor,
    AchievementDetail,
    AdminUser,
    Person,
    Researcher,
)
from tests.test_public import NOW, TestConfig, _strip_mysql_defaults


class AdminListTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.ctx = self.app.app_context()
        self.ctx.push()
        _strip_mysql_defaults()
        db.create_all()

        self.researcher = Researcher(name_ja="山田 太郎", is_active=1, is_public=0,
                                     created_at=NOW, updated_at=NOW)
        db.session.add(self.researcher)
        db.session.add(AdminUser(
            username="admin", password_hash=generate_password_hash("test-pass-123"),
            display_name="管理者", role="admin", is_active=1, created_at=NOW, updated_at=NOW,
        ))
        db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def login(self):
        response = self.client.post("/auth/login", data={"username": "admin", "password": "test-pass-123"})
        self.assertEqual(response.status_code, 302)

    def add(self, title, *, type_="PAPER", public=1, date="平成12年4月", authors=("山田太郎",),
            order=0, deleted=False):
        a = Achievement(
            researcher_id=self.researcher.researcher_id, achievement_type=type_, title=title,
            date_display=date, is_public=public, display_order=order,
            created_at=NOW, updated_at=NOW, deleted_at=NOW if deleted else None,
        )
        db.session.add(a)
        db.session.flush()
        db.session.add(AchievementDetail(achievement_id=a.achievement_id))
        for index, name in enumerate(authors, start=1):
            person = Person(name_ja=name, created_at=NOW, updated_at=NOW)
            db.session.add(person)
            db.session.flush()
            db.session.add(AchievementAuthor(
                achievement_id=a.achievement_id, person_id=person.person_id,
                author_name_display=name, author_order=index,
            ))
        db.session.commit()
        return a

    def page(self, **params):
        response = self.client.get("/achievements", query_string=params)
        self.assertEqual(response.status_code, 200)
        return response.get_data(as_text=True)

    def order_of(self, html, *titles):
        positions = [html.index(t) for t in titles]
        return positions == sorted(positions)

    # --- アクセス制御 -------------------------------------------------
    def test_requires_login(self):
        self.assertEqual(self.client.get("/achievements").status_code, 302)
        self.assertEqual(self.client.get("/").status_code, 302)

    # --- 全件表示 -----------------------------------------------------
    def test_shows_all_rows_not_just_fifty_and_excludes_deleted(self):
        for i in range(60):
            self.add(f"論文{i:02d}", date=f"平成{(i % 20) + 1}年4月", order=i)
        self.add("消去された論文", deleted=True)
        self.login()
        html = self.page()
        self.assertIn("60件", html)
        for i in (0, 30, 59):
            self.assertIn(f"論文{i:02d}", html)
        self.assertNotIn("消去された論文", html)

    def test_includes_non_public_with_badge(self):
        self.add("公開論文", public=1)
        self.add("非公開論文", public=0)
        self.login()
        html = self.page()
        self.assertIn("公開論文", html)
        self.assertIn("非公開論文", html)
        self.assertIn(">非公開</span>", html)
        self.assertIn(">公開</span>", html)

    # --- 並び順（date_start が未設定でも、原表記の和暦から並べる） ---
    def test_sorted_by_wareki_with_undated_last(self):
        self.add("昭和63年", date="昭和63年1月")
        self.add("令和5年", date="令和5年3月")
        self.add("平成12年", date="平成12年4月")
        self.add("日付なし", date=None)
        self.login()
        html = self.page()
        self.assertTrue(self.order_of(html, "令和5年", "平成12年", "昭和63年", "日付なし"))
        html = self.page(order="asc")
        self.assertTrue(self.order_of(html, "昭和63年", "平成12年", "令和5年", "日付なし"))

    # --- 種別の表示と絞り込み -----------------------------------------
    def test_type_label_and_filters(self):
        self.add("論文A", type_="学術論文")          # 日本語名のままでも扱える
        self.add("著書B", type_="BOOK")
        self.add("出版物C", type_="出版物")
        self.login()
        html = self.page()
        self.assertIn("学術論文", html)   # 種別名の表示（コードではなく名称）
        html = self.page(type="BOOK")
        self.assertIn("著書B", html)
        self.assertNotIn("論文A", html)
        html = self.page(type="PUBLICATION")
        self.assertIn("出版物C", html)
        html = self.page(type="'; DROP TABLE x;--")   # 不正な値は無視して全件
        self.assertIn("3件", html)

    def test_public_and_keyword_filters(self):
        self.add("教授ストラテジー論", public=1, authors=("山田太郎", "佐藤花子"))
        self.add("別の論文", public=0)
        self.login()
        self.assertIn("教授ストラテジー論", self.page(public="1"))
        self.assertNotIn("別の論文", self.page(public="1"))
        self.assertIn("別の論文", self.page(public="0"))
        self.assertNotIn("教授ストラテジー論", self.page(public="0"))
        self.assertIn("教授ストラテジー論", self.page(q="佐藤"))      # 著者でも検索できる
        self.assertNotIn("別の論文", self.page(q="ストラテジー"))

    # --- 表示 ---------------------------------------------------------
    def test_html_is_escaped_and_nav_has_logout_form(self):
        self.add("<script>alert(1)</script>")
        self.login()
        html = self.page()
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("/auth/logout", html)
        self.assertIn("csrf_token", html)

    def test_index_page_renders(self):
        self.login()
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("業績管理ツール", response.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()

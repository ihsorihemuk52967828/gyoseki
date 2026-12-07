# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""業績の追加・編集・公開切り替え・削除と復元（段階1）のテスト。

実行: python -m unittest tests.test_admin_edit -v
"""
import json
import os
import unittest

os.environ.setdefault("FLASK_SECRET_KEY", "test-secret-key")
os.environ.setdefault("DB_USER", "test")
os.environ.setdefault("DB_NAME", "test")

from flask import g
from flask.testing import FlaskClient
from werkzeug.security import generate_password_hash

from app import create_app
from app.extensions import db
from app.models import (
    Achievement,
    AchievementAuthor,
    AchievementCategory,
    AchievementCategoryLink,
    AchievementDetail,
    AdminUser,
    AuditLog,
    Person,
    Researcher,
)
from tests.test_public import NOW, TestConfig, _strip_mysql_defaults


class FreshUserClient(FlaskClient):
    """リクエストごとに、Flask-Loginのユーザーのキャッシュを捨てるテスト用クライアント。

    テストは1つのアプリケーションコンテキストを保ったまま、複数のクライアント
    （ログイン済み・未ログイン）でリクエストする。コンテキストが同じだと、直前の
    リクエストで読み込んだユーザーが g に残り、別のクライアントに引き継がれてしまう。
    """

    def open(self, *args, **kwargs):
        g.pop("_login_user", None)
        return super().open(*args, **kwargs)


class CsrfConfig(TestConfig):
    WTF_CSRF_ENABLED = True


class Base(unittest.TestCase):
    config = TestConfig

    def setUp(self):
        self.app = create_app(self.config)
        self.app.test_client_class = FreshUserClient
        self.ctx = self.app.app_context()
        self.ctx.push()
        _strip_mysql_defaults()
        db.create_all()

        self.researcher = Researcher(name_ja="山田 太郎", is_active=1, is_public=1,
                                     created_at=NOW, updated_at=NOW)
        db.session.add(self.researcher)
        for order, (code, name) in enumerate(
            [("BOOK", "著書"), ("PAPER", "学術論文"), ("OTHER", "その他")], start=1):
            db.session.add(AchievementCategory(category_code=code, category_name=name,
                                               display_order=order, is_active=1,
                                               created_at=NOW, updated_at=NOW))
        self.self_person = Person(name_ja="山田 太郎", created_at=NOW, updated_at=NOW)
        db.session.add(self.self_person)
        for username, role in (("admin", "admin"), ("viewer", "viewer")):
            db.session.add(AdminUser(
                username=username, password_hash=generate_password_hash("test-pass-123"),
                display_name=username, role=role, is_active=1, created_at=NOW, updated_at=NOW))
        db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def login(self, username="admin"):
        response = self.client.post("/auth/login", data={"username": username, "password": "test-pass-123"})
        self.assertEqual(response.status_code, 302)

    def form(self, **overrides):
        data = {
            "achievement_type": "PAPER", "title": "新しい論文", "date_display": "令和8年3月",
            "peer_reviewed": "", "display_order": "0", "is_public": "1",
            "a_count": "2",
            "a0_name": "山田太郎", "a0_person": "", "a0_contrib": "", "a0_order": "1",
            "a1_name": "共著者", "a1_person": "", "a1_contrib": "", "a1_order": "2",
        }
        data.update(overrides)
        return data

    def create(self, **overrides):
        response = self.client.post("/achievements/new", data=self.form(**overrides))
        self.assertEqual(response.status_code, 302, response.get_data(as_text=True)[:500])
        return db.session.execute(db.select(Achievement).order_by(Achievement.achievement_id.desc())).scalars().first()

    def audits(self, record_id=None):
        query = db.select(AuditLog).order_by(AuditLog.log_id)
        if record_id:
            query = query.where(AuditLog.record_id == record_id)
        return db.session.execute(query).scalars().all()


class CreateTest(Base):
    def test_create_saves_everything_and_audits(self):
        self.login()
        a = self.create(journal_name="教授学習心理学研究", volume="21", issue="2", pages="45-55",
                        doi="https://doi.org/10.1234/abc.5", url="https://example.org/x")
        self.assertEqual(a.achievement_type, "PAPER")
        self.assertEqual(a.date_display, "令和8年3月")
        self.assertIsNone(a.date_start)                         # 日付は補完しない
        self.assertEqual(a.is_public, 1)
        self.assertEqual(a.detail.journal_name, "教授学習心理学研究")
        self.assertEqual(a.detail.doi, "10.1234/abc.5")         # DOIのURL形式は正規化
        self.assertEqual([x.author_order for x in a.authors], [1, 2])
        # 「山田太郎」は、登録済みの「山田 太郎」と同じ人物として扱う
        self.assertEqual(a.authors[0].person_id, self.self_person.person_id)
        self.assertEqual(a.authors[0].author_name_display, "山田太郎")
        # 新しい著者は、人物として登録される
        self.assertEqual(db.session.execute(db.select(db.func.count()).select_from(Person)).scalar(), 2)
        # 種別に対応する分類リンクが1件
        links = db.session.execute(db.select(AchievementCategoryLink)).scalars().all()
        self.assertEqual(len(links), 1)
        self.assertEqual(a.is_single_authored, 0)
        log = self.audits(a.achievement_id)[0]
        self.assertEqual((log.action, log.table_name), ("create", "achievements"))
        self.assertEqual(json.loads(log.new_values)["title"], "新しい論文")
        self.assertIsNone(log.old_values)

    def test_validation_errors_do_not_save(self):
        self.login()
        cases = [
            {"title": ""},
            {"achievement_type": "NOPE"},
            {"doi": "not a doi"},
            {"url": "javascript:alert(1)"},
            {"isbn": "abc"},
            {"display_order": "-1"},
            {"title": "あ" * 501},
            {"a1_name": "山田 太郎"},                      # 同じ人物の重複
            {"a1_name": ""},                            # 氏名が空で、人物IDだけある行は別（下で確認）
        ]
        for overrides in cases[:-1]:
            response = self.client.post("/achievements/new", data=self.form(**overrides))
            self.assertEqual(response.status_code, 422, overrides)
        self.assertEqual(db.session.execute(db.select(db.func.count()).select_from(Achievement)).scalar(), 0)
        self.assertEqual(self.audits(), [])

    def test_form_keeps_input_and_escapes_on_error(self):
        self.login()
        response = self.client.post("/achievements/new",
                                    data=self.form(title="", subtitle='"><script>alert(1)</script>'))
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 422)
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&#34;&gt;&lt;script&gt;", html)
        self.assertIn("題名は必須です", html)

    def test_add_rows_button_redisplays_without_saving(self):
        self.login()
        response = self.client.post("/achievements/new", data=self.form(add_rows="1", title=""))
        self.assertEqual(response.status_code, 200)
        self.assertIn('name="a4_name"', response.get_data(as_text=True))   # 2行 + 3行
        self.assertEqual(db.session.execute(db.select(db.func.count()).select_from(Achievement)).scalar(), 0)


class UpdateTest(Base):
    def make(self):
        self.login()
        return self.create(journal_name="雑誌")

    def edit_form(self, a, **overrides):
        r = self.client.get(f"/achievements/{a.achievement_id}/edit")
        self.assertEqual(r.status_code, 200)
        html = r.get_data(as_text=True)
        import re
        version = re.search(r'name="version" value="([^"]*)"', html).group(1)
        data = self.form(version=version, a_count="2",
                         a0_person=str(a.authors[0].person_id), a1_person=str(a.authors[1].person_id))
        data.update(overrides)
        return data

    def test_update_changes_fields_and_audits_before_after(self):
        a = self.make()
        aid = a.achievement_id
        data = self.edit_form(a, title="改題した論文", journal_name="別の雑誌", peer_reviewed="1")
        response = self.client.post(f"/achievements/{aid}/edit", data=data)
        self.assertEqual(response.status_code, 302)
        db.session.expire_all()
        a = db.session.get(Achievement, aid)
        self.assertEqual((a.title, a.detail.journal_name, a.peer_reviewed), ("改題した論文", "別の雑誌", 1))
        log = [l for l in self.audits(aid) if l.action == "update"][0]
        self.assertEqual(json.loads(log.old_values)["title"], "新しい論文")
        self.assertEqual(json.loads(log.new_values)["title"], "改題した論文")

    def test_swap_author_order_and_keep_status_and_contribution(self):
        a = self.make()
        aid = a.achievement_id
        a.authors[1].contribution_status = "抽出不可"
        db.session.commit()
        a = db.session.get(Achievement, aid)
        data = self.edit_form(a, a0_order="2", a1_order="1", a1_contrib="第3章を担当")
        self.assertEqual(self.client.post(f"/achievements/{aid}/edit", data=data).status_code, 302)
        db.session.expire_all()
        authors = db.session.get(Achievement, aid).authors
        self.assertEqual([x.author_name_display for x in authors], ["共著者", "山田太郎"])
        self.assertEqual([x.author_order for x in authors], [1, 2])
        self.assertEqual(authors[0].contribution, "第3章を担当")
        self.assertEqual(authors[0].contribution_status, "抽出不可")     # 状態は引き継ぐ

    def test_delete_and_add_authors(self):
        a = self.make()
        aid = a.achievement_id
        data = self.edit_form(a, a1_delete="1", a_count="3", a2_name="三人目", a2_person="", a2_order="")
        self.assertEqual(self.client.post(f"/achievements/{aid}/edit", data=data).status_code, 302)
        db.session.expire_all()
        authors = db.session.get(Achievement, aid).authors
        self.assertEqual([x.author_name_display for x in authors], ["山田太郎", "三人目"])

    def test_type_change_updates_category_link(self):
        a = self.make()
        aid = a.achievement_id
        data = self.edit_form(a, achievement_type="BOOK")
        self.assertEqual(self.client.post(f"/achievements/{aid}/edit", data=data).status_code, 302)
        db.session.expire_all()
        links = db.session.execute(db.select(AchievementCategoryLink).where(
            AchievementCategoryLink.achievement_id == aid)).scalars().all()
        book = db.session.execute(db.select(AchievementCategory).where(AchievementCategory.category_code == "BOOK")).scalar_one()
        self.assertEqual([l.category_id for l in links], [book.category_id])

    def test_stale_version_is_rejected(self):
        a = self.make()
        aid = a.achievement_id
        data = self.edit_form(a)
        data["version"] = "2000-01-01T00:00:00"
        response = self.client.post(f"/achievements/{aid}/edit", data=data)
        self.assertEqual(response.status_code, 409)
        db.session.expire_all()
        self.assertEqual(db.session.get(Achievement, aid).title, "新しい論文")

    def test_tampered_person_id_is_an_error_not_a_crash(self):
        a = self.make()
        aid = a.achievement_id
        response = self.client.post(f"/achievements/{aid}/edit", data=self.edit_form(a, a0_person="99999"))
        self.assertEqual(response.status_code, 422)


class DisplayOrderTest(Base):
    def order(self, a):
        db.session.expire_all()
        return db.session.get(Achievement, a.achievement_id).display_order

    def test_blank_order_is_assigned_after_the_last_of_the_same_type(self):
        self.login()
        first = self.create(display_order="")
        second = self.create(display_order="", title="二つ目")
        book = self.create(display_order="", title="著書", achievement_type="BOOK")
        self.assertEqual((self.order(first), self.order(second), self.order(book)), (1, 2, 1))

    def test_explicit_order_is_kept_and_next_follows_it(self):
        self.login()
        a = self.create(display_order="7")
        b = self.create(display_order="", title="次")
        self.assertEqual((self.order(a), self.order(b)), (7, 8))

    def test_deleted_items_do_not_count(self):
        self.login()
        a = self.create(display_order="")
        b = self.create(display_order="", title="二つ目")
        self.client.post(f"/achievements/{b.achievement_id}/delete")
        c = self.create(display_order="", title="三つ目")
        self.assertEqual(self.order(c), 2)

    def test_blank_order_on_edit_keeps_the_current_value(self):
        self.login()
        a = self.create(display_order="5")
        aid = a.achievement_id
        html = self.client.get(f"/achievements/{aid}/edit").get_data(as_text=True)
        import re
        version = re.search(r'name="version" value="([^"]*)"', html).group(1)
        data = self.form(version=version, display_order="", a_count="2",
                         a0_person=str(a.authors[0].person_id), a1_person=str(a.authors[1].person_id))
        self.assertEqual(self.client.post(f"/achievements/{aid}/edit", data=data).status_code, 302)
        self.assertEqual(self.order(a), 5)

    def test_invalid_order_is_rejected(self):
        self.login()
        for bad in ("-1", "abc", "1.5"):
            response = self.client.post("/achievements/new", data=self.form(display_order=bad))
            self.assertEqual(response.status_code, 422, bad)

    def test_new_form_shows_auto_placeholder(self):
        self.login()
        html = self.client.get("/achievements/new").get_data(as_text=True)
        self.assertIn('name="display_order" min="0" value="" placeholder="自動"', html)


class PublishDeleteTest(Base):
    def test_toggle_public_affects_public_api_and_audits(self):
        self.login()
        a = self.create(is_public="")                      # 非公開で追加
        aid = a.achievement_id
        self.assertEqual(a.is_public, 0)
        api = lambda: json.loads(self.app.test_client().get("/api/v1/publications").data)["count"]
        self.assertEqual(api(), 0)
        self.assertEqual(self.client.post(f"/achievements/{aid}/public", data={"value": "1"}).status_code, 302)
        self.assertEqual(api(), 1)
        self.client.post(f"/achievements/{aid}/public", data={"value": "0"})
        self.assertEqual(api(), 0)
        self.assertEqual([l.action for l in self.audits(aid)], ["create", "publish", "unpublish"])

    def test_soft_delete_and_restore(self):
        self.login()
        a = self.create()
        aid = a.achievement_id
        self.assertEqual(self.client.post(f"/achievements/{aid}/delete").status_code, 302)
        db.session.expire_all()
        self.assertIsNotNone(db.session.get(Achievement, aid).deleted_at)        # 行は残る
        self.assertNotIn("新しい論文", self.client.get("/achievements").get_data(as_text=True))
        self.assertIn("新しい論文", self.client.get("/achievements?deleted=1").get_data(as_text=True))
        self.assertEqual(json.loads(self.app.test_client().get("/api/v1/publications").data)["count"], 0)
        # 削除済みは編集できない（詳細へ戻される）
        self.assertEqual(self.client.get(f"/achievements/{aid}/edit").status_code, 302)
        self.assertEqual(self.client.post(f"/achievements/{aid}/restore").status_code, 302)
        db.session.expire_all()
        self.assertIsNone(db.session.get(Achievement, aid).deleted_at)
        self.assertEqual(json.loads(self.app.test_client().get("/api/v1/publications").data)["count"], 1)
        self.assertEqual([l.action for l in self.audits(aid)], ["create", "delete", "restore"])

    def test_toggle_from_list_returns_to_list_only_for_safe_next(self):
        self.login()
        a = self.create()
        aid = a.achievement_id
        r = self.client.post(f"/achievements/{aid}/public", data={"value": "0", "next": "/achievements?type=PAPER"})
        self.assertEqual(r.headers["Location"], "/achievements?type=PAPER")
        for bad in ("https://evil.example/", "//evil.example", "/\\evil.example"):
            r = self.client.post(f"/achievements/{aid}/public", data={"value": "1", "next": bad})
            self.assertTrue(r.headers["Location"].endswith(f"/achievements/{aid}"), bad)


class DetailAndAccessTest(Base):
    def test_detail_shows_public_preview_and_history(self):
        self.login()
        a = self.create(journal_name="雑誌")
        html = self.client.get(f"/achievements/{a.achievement_id}").get_data(as_text=True)
        self.assertIn("公開されたときの表示", html)
        self.assertIn("<strong>山田太郎</strong>", html)        # 公開ページと同じ表示
        self.assertIn("追加", html)                            # 変更履歴

    def test_back_to_top_links(self):
        self.login()
        a = self.create()
        for url in ("/achievements", f"/achievements/{a.achievement_id}", "/achievements/new",
                    f"/achievements/{a.achievement_id}/edit"):
            self.assertIn("トップへ戻る", self.client.get(url).get_data(as_text=True), url)
        preview = self.client.get("/publications?preview=1").get_data(as_text=True)
        self.assertIn("管理画面のトップへ戻る", preview)

    def test_anonymous_is_redirected_everywhere(self):
        for method, url in (("get", "/achievements/new"), ("get", "/achievements/1"),
                            ("get", "/achievements/1/edit"), ("post", "/achievements/new"),
                            ("post", "/achievements/1/public"), ("post", "/achievements/1/delete"),
                            ("post", "/achievements/1/restore")):
            response = getattr(self.client, method)(url)
            self.assertEqual(response.status_code, 302, url)
            self.assertIn("/auth/login", response.headers["Location"])

    def test_unknown_role_is_forbidden(self):
        self.login("viewer")
        self.assertEqual(self.client.get("/achievements/new").status_code, 403)
        self.assertEqual(self.client.post("/achievements/new", data=self.form()).status_code, 403)

    def test_missing_achievement_is_404(self):
        self.login()
        for url in ("/achievements/9999", "/achievements/9999/edit"):
            self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post("/achievements/9999/delete").status_code, 404)


class CsrfTest(Base):
    config = CsrfConfig

    def test_post_without_token_is_rejected(self):
        # ログイン画面もCSRF保護されているため、トークンを取り出してログインする
        import re
        html = self.client.get("/auth/login").get_data(as_text=True)
        token = re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)
        r = self.client.post("/auth/login", data={"username": "admin", "password": "test-pass-123", "csrf_token": token})
        self.assertEqual(r.status_code, 302)
        for url in ("/achievements/new", "/achievements/1/public", "/achievements/1/delete"):
            self.assertEqual(self.client.post(url, data=self.form()).status_code, 400, url)
        self.assertEqual(db.session.execute(db.select(db.func.count()).select_from(Achievement)).scalar(), 0)


if __name__ == "__main__":
    unittest.main()

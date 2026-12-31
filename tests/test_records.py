# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""その他の記録（経歴・学歴・資格・学会・担当授業・社会貢献）のテスト。

実行: python -m unittest tests.test_records -v
"""
import json
import os
import re
import unittest
from datetime import date

os.environ.setdefault("FLASK_SECRET_KEY", "test-secret-key")
os.environ.setdefault("DB_USER", "test")
os.environ.setdefault("DB_NAME", "test")

from app.extensions import db
from app.models import AuditLog, SocialActivityCategory
from app.models.education import EducationActivityCategory
from app.services import records as rec
from tests.test_admin_edit import Base, CsrfConfig
from tests.test_public import NOW

# 各記録の、最小の有効な入力
VALID = {
    "career": {"institution": "テスト大学", "start_date_display": "令和2年4月", "start_date": "2020-04-01",
               "end_date_display": "令和3年3月", "end_date": "2021-03-31"},
    "education": {"institution": "X大学", "event_type": "卒業", "event_date_display": "令和2年3月",
                  "event_date": "2020-03-31"},
    "qualifications": {"qualification_name": "テスト免許", "date_display": "令和2年3月", "acquired_date": "2020-03-01"},
    "societies": {"organization_name": "テスト学会", "start_date": "2020-04-01", "end_date": "2021-03-31"},
    "teaching": {"institution": "A大学", "course_name": "テスト授業", "start_date": "2020-04-01",
                 "end_date": "2021-03-31"},
    "social": {"title": "テスト活動", "start_date": "2020-04-01"},
    "education_activity": {"title": "テスト教育活動", "start_date": "2020-04-01"},
    "grants": {"grant_type": "科学研究費補助金（基盤研究C）", "research_title": "テスト研究", "role": "分担者",
               "start_date": "2020-04-01", "end_date": "2023-03-31", "amount": "1,500,000", "amount_unit": "円"},
}
# 一覧で、題名の代わりに表示される項目（検索・表示の確認用）
LABEL = {"career": "テスト大学", "education": "X大学", "qualifications": "テスト免許",
         "societies": "テスト学会", "teaching": "テスト授業", "social": "テスト活動",
         "education_activity": "テスト教育活動", "grants": "テスト研究"}
REQUIRED = {"career": "institution", "education": "institution", "qualifications": "qualification_name",
            "societies": "organization_name", "teaching": "course_name", "social": "title",
            "education_activity": "title", "grants": "research_title"}


class RecordsBase(Base):
    def setUp(self):
        super().setUp()
        cols = {c.name for c in SocialActivityCategory.__table__.columns}
        values = {"category_code": "S01", "category_name": "委員等", "display_order": 1, "is_active": 1,
                  "created_at": None, "updated_at": None}
        values["created_at"] = NOW
        values["updated_at"] = NOW
        db.session.add(SocialActivityCategory(**{k: v for k, v in values.items() if k in cols}))
        edu_cols = {c.name for c in EducationActivityCategory.__table__.columns}
        for order, (code, name) in enumerate([("E01", "教育方法の実践例"), ("E02", "作成した教科書、教材")], start=1):
            row = {"category_code": code, "category_name": name, "display_order": order, "is_active": 1,
                   "created_at": NOW, "updated_at": NOW}
            db.session.add(EducationActivityCategory(**{k: v for k, v in row.items() if k in edu_cols}))
        db.session.commit()
        self.category_id = db.session.execute(db.select(SocialActivityCategory)).scalar_one().category_id
        self.edu_ids = [str(c.category_id) for c in db.session.execute(
            db.select(EducationActivityCategory).order_by(EducationActivityCategory.display_order)).scalars()]

    def data(self, slug, **overrides):
        data = dict(VALID[slug])
        data.update({"display_order": "0", "is_public": "1"})
        if slug == "social":
            data["category_id"] = str(self.category_id)          # 社会貢献は、分類が必須
        if slug == "education_activity":
            data["categories"] = [self.edu_ids[0]]                # 教育活動は、分類が1つ以上必須
        data.update(overrides)
        return data

    def create(self, slug, **overrides):
        response = self.client.post(f"/records/{slug}/new", data=self.data(slug, **overrides))
        self.assertEqual(response.status_code, 302, (slug, response.get_data(as_text=True)[:400]))
        spec = rec.get_spec(slug)
        return db.session.execute(
            db.select(spec.model).order_by(getattr(spec.model, spec.pk).desc())).scalars().first()

    def audits(self, slug, record_id=None):
        spec = rec.get_spec(slug)
        query = db.select(AuditLog).where(AuditLog.table_name == spec.table).order_by(AuditLog.log_id)
        if record_id is not None:
            query = query.where(AuditLog.record_id == record_id)
        return db.session.execute(query).scalars().all()

    def version_of(self, slug, record_id):
        html = self.client.get(f"/records/{slug}/{record_id}/edit").get_data(as_text=True)
        return re.search(r'name="version" value="([^"]*)"', html).group(1)


class EachRecordTest(RecordsBase):
    def test_every_record_type_supports_the_full_cycle(self):
        self.login()
        for slug, spec in rec.SPECS.items():
            with self.subTest(slug=slug):
                # 一覧・追加画面が開く
                self.assertEqual(self.client.get(f"/records/{slug}").status_code, 200)
                self.assertEqual(self.client.get(f"/records/{slug}/new").status_code, 200)

                # 追加 → 監査ログ
                record = self.create(slug)
                rid = rec.pk_value(spec, record)
                self.assertEqual(record.is_public, 1)
                self.assertIsNone(record.deleted_at)
                self.assertEqual([l.action for l in self.audits(slug, rid)], ["create"])
                self.assertIn(LABEL[slug], self.client.get(f"/records/{slug}").get_data(as_text=True))

                # 編集 → 変更前後が記録される
                field = REQUIRED[slug]
                data = self.data(slug, version=self.version_of(slug, rid), **{field: "変更後の値"})
                self.assertEqual(self.client.post(f"/records/{slug}/{rid}/edit", data=data).status_code, 302)
                db.session.expire_all()
                self.assertEqual(getattr(db.session.get(spec.model, rid), field), "変更後の値")
                log = [l for l in self.audits(slug, rid) if l.action == "update"][0]
                self.assertEqual(json.loads(log.old_values)[field], VALID[slug][field] if field in VALID[slug] else LABEL[slug])
                self.assertEqual(json.loads(log.new_values)[field], "変更後の値")

                # 公開切り替え → 削除 → 復元
                self.client.post(f"/records/{slug}/{rid}/public", data={"value": "0"})
                db.session.expire_all()
                self.assertEqual(db.session.get(spec.model, rid).is_public, 0)
                self.client.post(f"/records/{slug}/{rid}/delete")
                db.session.expire_all()
                self.assertIsNotNone(db.session.get(spec.model, rid).deleted_at)          # 行は残る
                self.assertNotIn("変更後の値", self.client.get(f"/records/{slug}").get_data(as_text=True))
                self.assertIn("変更後の値", self.client.get(f"/records/{slug}?deleted=1").get_data(as_text=True))
                self.client.post(f"/records/{slug}/{rid}/restore")
                db.session.expire_all()
                self.assertIsNone(db.session.get(spec.model, rid).deleted_at)
                self.assertEqual([l.action for l in self.audits(slug, rid)],
                                 ["create", "update", "unpublish", "delete", "restore"])

    def test_required_and_format_errors_do_not_save(self):
        self.login()
        for slug, spec in rec.SPECS.items():
            with self.subTest(slug=slug):
                field = REQUIRED[slug]
                for overrides in ({field: ""}, {field: "あ" * 600}):
                    response = self.client.post(f"/records/{slug}/new", data=self.data(slug, **overrides))
                    self.assertEqual(response.status_code, 422, (slug, overrides))
                date_field = next(f.name for f in spec.fields if f.kind == "date")
                response = self.client.post(f"/records/{slug}/new", data=self.data(slug, **{date_field: "2020/04/01"}))
                self.assertEqual(response.status_code, 422)
                response = self.client.post(f"/records/{slug}/new", data=self.data(slug, display_order="-5"))
                self.assertEqual(response.status_code, 422)
                self.assertEqual(db.session.execute(db.select(db.func.count()).select_from(spec.model)).scalar(), 0)
                self.assertEqual(self.audits(slug), [])

    def test_stale_version_is_rejected(self):
        self.login()
        record = self.create("career")
        rid = record.career_id
        data = self.data("career", version="2000-01-01T00:00:00", institution="上書きされる")
        self.assertEqual(self.client.post(f"/records/career/{rid}/edit", data=data).status_code, 409)
        db.session.expire_all()
        self.assertEqual(db.session.get(type(record), rid).institution, "テスト大学")

    def test_deleted_record_cannot_be_edited(self):
        self.login()
        record = self.create("qualifications")
        rid = record.qualification_id
        self.client.post(f"/records/qualifications/{rid}/delete")
        data = self.data("qualifications", version=self.version_of("qualifications", rid), qualification_name="変更")
        self.assertEqual(self.client.post(f"/records/qualifications/{rid}/edit", data=data).status_code, 400)


class SpecificBehaviorTest(RecordsBase):
    def test_social_category_select(self):
        self.login()
        record = self.create("social", category_id=str(self.category_id))
        self.assertEqual(record.category_id, self.category_id)
        for bad in ("9999", ""):                                   # 存在しない分類、未選択（必須）
            response = self.client.post("/records/social/new", data=self.data("social", category_id=bad))
            self.assertEqual(response.status_code, 422, bad)
        self.assertIn("委員等", self.client.get("/records/social").get_data(as_text=True))   # 分類名を表示

    def test_list_is_sorted_by_date_and_searchable_and_escaped(self):
        self.login()
        self.create("teaching", course_name="新しい授業", start_date="2020-04-01")
        self.create("teaching", course_name="古い授業", start_date="1990-04-01")
        self.create("teaching", course_name="日付なし", start_date="")
        self.create("teaching", course_name="<b>危険</b>", start_date="2010-04-01")
        html = self.client.get("/records/teaching").get_data(as_text=True)
        positions = [html.index(t) for t in ("古い授業", "&lt;b&gt;危険", "新しい授業", "日付なし")]
        self.assertEqual(positions, sorted(positions))                 # 古い順、日付なしは末尾
        self.assertNotIn("<b>危険</b>", html)
        only = self.client.get("/records/teaching?q=古い").get_data(as_text=True)
        self.assertIn("古い授業", only)
        self.assertNotIn("新しい授業", only)
        self.assertIn("1件（全4件中）", only)

    def test_public_filter(self):
        self.login()
        self.create("societies", organization_name="公開学会", is_public="1")
        self.create("societies", organization_name="非公開学会", is_public="")
        self.assertNotIn("非公開学会", self.client.get("/records/societies?public=1").get_data(as_text=True))
        self.assertNotIn("公開学会", self.client.get("/records/societies?public=0").get_data(as_text=True).replace("非公開学会", ""))

    def test_index_shows_counts_and_back_links(self):
        self.login()
        self.create("career")
        html = self.client.get("/records").get_data(as_text=True)
        self.assertIn("1件", html)
        for slug in rec.SPECS:
            self.assertIn(f"/records/{slug}", html)
        for url in ("/records", "/records/career", "/records/career/new"):
            self.assertIn("トップへ戻る", self.client.get(url).get_data(as_text=True), url)

    def test_unknown_slug_and_missing_record_are_404(self):
        self.login()
        self.assertEqual(self.client.get("/records/nothing").status_code, 404)
        self.assertEqual(self.client.get("/records/career/9999/edit").status_code, 404)
        self.assertEqual(self.client.post("/records/career/9999/delete").status_code, 404)


class DateRulesTest(unittest.TestCase):
    def check(self, slug, **values):
        spec = rec.get_spec(slug)
        base = {f.name: None for f in spec.fields}
        base.update(values)
        return rec.check_dates(spec, base)

    def test_correct_dates_have_no_warnings(self):
        self.assertEqual(self.check("career", start_date=date(2007, 4, 1), start_date_display="平成19年4月",
                                    end_date=date(2026, 3, 31), end_date_display="令和8年3月31日"), [])
        self.assertEqual(self.check("education", event_type="入学", event_date=date(1984, 4, 1),
                                    event_date_display="昭和59年4月"), [])
        self.assertEqual(self.check("education", event_type="卒業", event_date=date(1984, 3, 31),
                                    event_date_display="昭和59年3月"), [])

    def test_end_must_be_month_end_and_start_month_start(self):
        w = self.check("career", end_date=date(1997, 3, 1), end_date_display="平成9年3月")
        self.assertTrue(any("月末日ではありません" in m for m in w))
        w = self.check("career", start_date=date(1997, 4, 15), start_date_display="平成9年4月")
        self.assertTrue(any("月初日ではありません" in m for m in w))
        # 学歴：修了（終了にあたる出来事）は月末日
        w = self.check("education", event_type="修了", event_date=date(1986, 3, 1), event_date_display="昭和61年3月")
        self.assertTrue(any("月末日ではありません" in m for m in w))

    def test_display_mismatch_is_reported(self):
        w = self.check("career", end_date=date(1997, 3, 31), end_date_display="平成9年4月")
        self.assertTrue(any("年月が一致しません" in m for m in w))

    def test_unknown_event_type_and_empty_dates_have_no_rule(self):
        self.assertEqual(self.check("education", event_type="その他", event_date=date(1984, 3, 15)), [])
        self.assertEqual(self.check("career"), [])
        self.assertEqual(self.check("teaching", start_date=date(2020, 2, 1), end_date=date(2020, 2, 29)), [])   # 閏年の月末


class DateWarningsInUiTest(RecordsBase):
    def test_warning_is_shown_after_saving_but_saving_is_not_blocked(self):
        self.login()
        response = self.client.post("/records/career/new", data=self.data("career", end_date="2021-03-01"),
                                    follow_redirects=True)
        html = response.get_data(as_text=True)
        self.assertIn("追加しました", html)
        self.assertIn("月末日ではありません", html)

    def test_no_warning_for_correct_dates(self):
        self.login()
        html = self.client.post("/records/career/new", data=self.data("career"), follow_redirects=True).get_data(as_text=True)
        self.assertNotIn("注意：", html)


class AccessTest(RecordsBase):
    def test_anonymous_is_redirected_and_unknown_role_is_forbidden(self):
        for method, url in (("get", "/records"), ("get", "/records/career"), ("get", "/records/career/new"),
                            ("post", "/records/career/new"), ("get", "/records/career/1/edit"),
                            ("post", "/records/career/1/public"), ("post", "/records/career/1/delete"),
                            ("post", "/records/career/1/restore")):
            response = getattr(self.client, method)(url)
            self.assertEqual(response.status_code, 302, url)
            self.assertIn("/auth/login", response.headers["Location"])
        self.login("viewer")
        self.assertEqual(self.client.get("/records/career").status_code, 403)
        self.assertEqual(self.client.post("/records/career/new", data=self.data("career")).status_code, 403)

    def test_unsafe_next_is_ignored(self):
        self.login()
        record = self.create("career")
        rid = record.career_id
        r = self.client.post(f"/records/career/{rid}/public", data={"value": "0", "next": "/records/career"})
        self.assertEqual(r.headers["Location"], "/records/career")
        for bad in ("https://evil.example/", "//evil.example", "/\\evil.example"):
            r = self.client.post(f"/records/career/{rid}/public", data={"value": "1", "next": bad})
            self.assertTrue(r.headers["Location"].endswith(f"/records/career/{rid}/edit"), bad)


class RecordsCsrfTest(RecordsBase):
    config = CsrfConfig

    def test_post_without_token_is_rejected(self):
        html = self.client.get("/auth/login").get_data(as_text=True)
        token = re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)
        r = self.client.post("/auth/login", data={"username": "admin", "password": "test-pass-123", "csrf_token": token})
        self.assertEqual(r.status_code, 302)
        for url in ("/records/career/new", "/records/career/1/public", "/records/career/1/delete"):
            self.assertEqual(self.client.post(url, data=self.data("career")).status_code, 400, url)


if __name__ == "__main__":
    unittest.main()

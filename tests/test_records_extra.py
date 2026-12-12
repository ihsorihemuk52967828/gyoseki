# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""教育活動（分類の複数選択）と研究助成（共同研究者の行・金額）のテスト。

実行: python -m unittest tests.test_records_extra -v
"""
import json
import re
import unittest
from decimal import Decimal

from app.extensions import db
from app.models import Person
from app.models.education import EducationActivityCategoryLink
from app.models.grants import ResearchGrantMember
from app.services import records as rec
from tests.test_records import RecordsBase


class EducationActivityTest(RecordsBase):
    def links(self, activity_id):
        rows = db.session.execute(db.select(EducationActivityCategoryLink).where(
            EducationActivityCategoryLink.activity_id == activity_id)).scalars().all()
        return sorted(str(r.category_id) for r in rows)

    def test_category_is_required(self):
        self.login()
        response = self.client.post("/records/education_activity/new",
                                    data={"title": "分類なし", "display_order": "0"})
        self.assertEqual(response.status_code, 422)
        self.assertIn("1つ以上選んでください", response.get_data(as_text=True))
        self.assertEqual(self.audits("education_activity"), [])

    def test_invalid_category_value_is_ignored_and_counts_as_missing(self):
        self.login()
        response = self.client.post("/records/education_activity/new",
                                    data={"title": "不正な分類", "categories": ["99999"], "display_order": "0"})
        self.assertEqual(response.status_code, 422)

    def test_create_with_several_categories_and_edit(self):
        self.login()
        a = self.create("education_activity", categories=self.edu_ids)
        aid = a.activity_id
        self.assertEqual(self.links(aid), sorted(self.edu_ids))
        self.assertIn("E01・E02", self.client.get("/records/education_activity").get_data(as_text=True))

        # 編集：1つだけに絞る
        data = self.data("education_activity", categories=[self.edu_ids[1]],
                         version=self.version_of("education_activity", aid))
        self.assertEqual(self.client.post(f"/records/education_activity/{aid}/edit", data=data).status_code, 302)
        self.assertEqual(self.links(aid), [self.edu_ids[1]])

        # 変更履歴に、分類の変更前後が残る
        log = [l for l in self.audits("education_activity", aid) if l.action == "update"][0]
        self.assertEqual(json.loads(log.old_values)["categories"], sorted(self.edu_ids))
        self.assertEqual(json.loads(log.new_values)["categories"], [self.edu_ids[1]])

    def test_edit_form_checks_current_categories(self):
        self.login()
        a = self.create("education_activity", categories=[self.edu_ids[1]])
        html = self.client.get(f"/records/education_activity/{a.activity_id}/edit").get_data(as_text=True)
        checked = re.findall(r'name="categories" value="(\d+)" checked', html)
        self.assertEqual(checked, [self.edu_ids[1]])
        self.assertIn("E01 教育方法の実践例", html)          # 分類の表示は、コードと名称

    def test_delete_keeps_links_and_restore_works(self):
        self.login()
        a = self.create("education_activity", categories=self.edu_ids)
        aid = a.activity_id
        self.client.post(f"/records/education_activity/{aid}/delete")
        self.assertEqual(self.links(aid), sorted(self.edu_ids))        # 論理削除なので、分類は残る
        self.client.post(f"/records/education_activity/{aid}/restore")
        self.assertIsNone(db.session.get(rec.get_spec("education_activity").model, aid).deleted_at)


class RecordDisplayOrderTest(RecordsBase):
    def order(self, slug, record):
        db.session.expire_all()
        spec = rec.get_spec(slug)
        return db.session.get(spec.model, rec.pk_value(spec, record)).display_order

    def test_blank_order_follows_the_last_one_in_the_table(self):
        self.login()
        a = self.create("teaching", display_order="")
        b = self.create("teaching", display_order="")
        c = self.create("career", display_order="")           # 表ごとに別の番号
        self.assertEqual((self.order("teaching", a), self.order("teaching", b), self.order("career", c)), (1, 2, 1))

    def test_explicit_order_is_kept(self):
        self.login()
        a = self.create("teaching", display_order="10")
        b = self.create("teaching", display_order="")
        self.assertEqual((self.order("teaching", a), self.order("teaching", b)), (10, 11))

    def test_blank_order_on_edit_keeps_the_value(self):
        self.login()
        a = self.create("teaching", display_order="4")
        pk = rec.pk_value(rec.get_spec("teaching"), a)
        data = self.data("teaching", display_order="", version=self.version_of("teaching", pk))
        self.assertEqual(self.client.post(f"/records/teaching/{pk}/edit", data=data).status_code, 302)
        self.assertEqual(self.order("teaching", a), 4)

    def test_invalid_order_is_rejected(self):
        self.login()
        for bad in ("-1", "x"):
            response = self.client.post("/records/teaching/new", data=self.data("teaching", display_order=bad))
            self.assertEqual(response.status_code, 422, bad)


class GrantTest(RecordsBase):
    def members(self, grant_id):
        return db.session.execute(db.select(ResearchGrantMember).where(
            ResearchGrantMember.grant_id == grant_id).order_by(ResearchGrantMember.display_order)).scalars().all()

    def rows(self, *rows, count=None):
        """共同研究者の行のフォーム値。rows は (氏名, 役割, 順, id, 人物ID, 削除) の並び。"""
        data = {"members_count": str(count if count is not None else len(rows))}
        for i, row in enumerate(rows):
            name, role, order, mid, pid, delete = (list(row) + [""] * 6)[:6]
            data.update({f"members_{i}_name": name, f"members_{i}_role": role, f"members_{i}_order": order,
                         f"members_{i}_id": mid, f"members_{i}_person": pid})
            if delete:
                data[f"members_{i}_delete"] = "1"
        return data

    def test_create_with_members_links_people(self):
        self.login()
        g = self.create("grants", **self.rows(("山田太郎", "分担者", ""), ("新しい代表者", "代表者", "")))
        gid = g.grant_id
        members = self.members(gid)
        self.assertEqual([(m.person_name, m.member_role, m.display_order) for m in members],
                         [("山田太郎", "分担者", 1), ("新しい代表者", "代表者", 2)])
        # 「山田太郎」は、登録済みの「山田 太郎」と同じ人物（空白の違いは無視）。新しい人物は登録される
        self.assertEqual(members[0].person_id, self.self_person.person_id)
        self.assertEqual(db.session.get(Person, members[1].person_id).name_ja, "新しい代表者")

    def test_update_reorders_deletes_adds_and_keeps_ids(self):
        self.login()
        g = self.create("grants", **self.rows(("山田太郎", "分担者", ""), ("代表者A", "代表者", ""), ("三人目", "分担者", "")))
        gid = g.grant_id
        m1, m2, m3 = self.members(gid)
        data = self.data("grants", version=self.version_of("grants", gid), **self.rows(
            (m1.person_name, "分担者", "3", str(m1.grant_member_id), str(m1.person_id)),
            (m2.person_name, "研究代表者", "1", str(m2.grant_member_id), str(m2.person_id)),
            (m3.person_name, "", "2", str(m3.grant_member_id), str(m3.person_id), "delete"),
            ("追加の人", "分担者", "", "", ""),
            ("", "", "", "", ""),                                       # 空の行は無視
        ))
        self.assertEqual(self.client.post(f"/records/grants/{gid}/edit", data=data).status_code, 302)
        db.session.expire_all()
        members = self.members(gid)
        self.assertEqual([(m.person_name, m.display_order) for m in members],
                         [("代表者A", 1), ("山田太郎", 2), ("追加の人", 3)])
        # 残した行の番号（ID）は変わらない。外した行は消える
        by_name = {m.person_name: m.grant_member_id for m in members}
        self.assertEqual(by_name["山田太郎"], m1.grant_member_id)
        self.assertEqual(by_name["代表者A"], m2.grant_member_id)
        self.assertNotIn(m3.grant_member_id, by_name.values())
        self.assertEqual(members[0].member_role, "研究代表者")
        # 変更履歴に共同研究者の変更前後が残る
        log = [l for l in self.audits("grants", gid) if l.action == "update"][0]
        self.assertEqual(len(json.loads(log.old_values)["members"]), 3)
        self.assertEqual([m["name"] for m in json.loads(log.new_values)["members"]], ["代表者A", "山田太郎", "追加の人"])

    def test_member_validation_errors_do_not_save(self):
        self.login()
        cases = [
            self.rows(("あ" * 201, "分担者", "")),                       # 氏名が長すぎる
            self.rows(("氏名", "あ" * 101, "")),                          # 役割が長すぎる
            self.rows(("氏名", "分担者", "x")),                           # 順が整数でない
            self.rows(("", "分担者", "", "", "1")),                       # 氏名が空で人物IDだけ
            self.rows(("氏名", "分担者", "", "", "99999")),               # 存在しない人物ID
        ]
        for rows in cases:
            response = self.client.post("/records/grants/new", data=self.data("grants", **rows))
            self.assertEqual(response.status_code, 422, rows)
        self.assertEqual(self.audits("grants"), [])

    def test_add_rows_button_redisplays_without_saving(self):
        self.login()
        response = self.client.post("/records/grants/new", data=self.data(
            "grants", add_rows="1", research_title="", **self.rows(("山田太郎", "分担者", ""))))
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn('name="members_3_name"', html)                     # 1行 + 3行
        self.assertNotIn("研究テーマは必須です", html)
        self.assertEqual(self.audits("grants"), [])

    def test_amount_parsing(self):
        self.login()
        for text, expected in (("1,500,000", Decimal("1500000")), ("１２３４５", Decimal("12345")),
                               ("1234.5", Decimal("1234.50")), ("", None)):
            g = self.create("grants", amount=text)
            db.session.expire_all()
            amount = db.session.get(rec.get_spec("grants").model, g.grant_id).amount
            if expected is None:
                self.assertIsNone(amount, text)
            else:
                self.assertEqual(amount, expected, text)
        # フォームには、末尾に .00 を付けずに戻す
        g = self.create("grants", amount="2000000")
        html = self.client.get(f"/records/grants/{g.grant_id}/edit").get_data(as_text=True)
        self.assertIn('name="amount" value="2000000"', html)

    def test_invalid_amount_is_rejected(self):
        self.login()
        for text in ("abc", "-100", "1.234", "12345678901234", "1e3", "NaN"):
            response = self.client.post("/records/grants/new", data=self.data("grants", amount=text))
            self.assertEqual(response.status_code, 422, text)

    def test_date_rules_apply_to_grants(self):
        spec = rec.get_spec("grants")
        from datetime import date
        values = {"start_date": date(2020, 4, 2), "end_date": date(2023, 3, 30)}
        warnings = rec.check_dates(spec, values)
        self.assertEqual(len(warnings), 2)
        self.assertEqual(rec.check_dates(spec, {"start_date": date(2020, 4, 1), "end_date": date(2023, 3, 31)}), [])

    def test_html_is_escaped_in_member_rows(self):
        self.login()
        response = self.client.post("/records/grants/new", data=self.data(
            "grants", research_title="", **self.rows(('<script>alert(1)</script>', '"><b>', ""))))
        html = response.get_data(as_text=True)
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertNotIn('"><b>', html)

    def test_stale_member_id_is_treated_as_a_new_row(self):
        self.login()
        g = self.create("grants", **self.rows(("山田太郎", "分担者", "")))
        gid = g.grant_id
        data = self.data("grants", version=self.version_of("grants", gid),
                         **self.rows(("山田太郎", "分担者", "1", "999999", "")))
        self.assertEqual(self.client.post(f"/records/grants/{gid}/edit", data=data).status_code, 302)
        db.session.expire_all()
        self.assertEqual(len(self.members(gid)), 1)                       # 元の行は消え、新しい行が1つ


if __name__ == "__main__":
    unittest.main()

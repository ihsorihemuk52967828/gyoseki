# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""履歴書の出力・年号変換（DBに触れない部分）のテスト。"""
import datetime
import unittest

from app.services.era import convert_era_text, date_to_text, era_of
from app.services.export_rirekisho import (
    activity_text,
    build_workbook,
    career_text,
    education_text,
    full_age,
    group_courses,
    qualification_text,
    society_text,
    split_emergency,
    split_period,
)


def ident(text):
    return text


class TestEra(unittest.TestCase):
    def test_era_boundaries(self):
        self.assertEqual(era_of(datetime.date(1989, 1, 7)), ("昭和", 64))
        self.assertEqual(era_of(datetime.date(1989, 1, 8)), ("平成", 1))
        self.assertEqual(era_of(datetime.date(2019, 4, 30)), ("平成", 31))
        self.assertEqual(era_of(datetime.date(2019, 5, 1)), ("令和", 1))

    def test_date_to_text(self):
        self.assertEqual(date_to_text(datetime.date(2026, 3, 31)), "令和8年3月")
        self.assertEqual(date_to_text(datetime.date(1989, 4, 1)), "平成元年4月")
        self.assertEqual(date_to_text(datetime.date(2026, 3, 31), "seireki", "ymd"), "2026年3月31日")

    def test_to_seireki(self):
        self.assertEqual(convert_era_text("昭和63年4月", "seireki"), "1988年4月")
        self.assertEqual(convert_era_text("平成元年11月", "seireki"), "1989年11月")
        self.assertEqual(convert_era_text("平成9年3月まで", "seireki"), "1997年3月まで")
        self.assertEqual(convert_era_text("印刷中", "seireki"), "印刷中")

    def test_to_wareki(self):
        self.assertEqual(convert_era_text("1960年5月16日", "wareki"), "昭和35年5月16日")
        self.assertEqual(convert_era_text("2026年3月", "wareki"), "令和8年3月")
        self.assertEqual(convert_era_text("2005–2007年度", "wareki"), "2005–2007年度")
        self.assertEqual(convert_era_text("昭和59年3月", "wareki"), "昭和59年3月")


class TestText(unittest.TestCase):
    def test_education(self):
        rec = {"institution": "東北大学大学院", "faculty": "教育学研究科",
               "department": "教育心理学専攻 博士課程前期2年の課程", "event_type": "修了", "degree": "教育学修士"}
        self.assertEqual(education_text(rec),
                         "東北大学大学院教育学研究科教育心理学専攻博士課程前期2年の課程\u3000修了（教育学修士）")

    def test_qualification(self):
        q = {"name": "中学校教諭一級普通免許状（国語）", "registration_number": "昭58中一普第2068号", "issuer": "宮城県教育委員会"}
        self.assertEqual(qualification_text(q), "中学校教諭一級普通免許状（国語）\u3000昭58中一普第2068号（宮城県教育委員会）")

    def test_career_order_is_institution_position_department(self):
        c = {"institution": "九州大学", "position": "准教授", "department": "大学院人間環境学研究院", "end_raw": "令和8年3月"}
        self.assertEqual(career_text(c, ident, False), "九州大学\u3000准教授\u3000大学院人間環境学研究院")
        self.assertEqual(career_text(c, ident, True), "九州大学\u3000准教授\u3000大学院人間環境学研究院（令和8年3月まで）")

    def test_split_period(self):
        self.assertEqual(split_period("平成３年８月（平成５年３月31日まで）"), ("平成３年８月", "平成５年３月31日まで"))
        self.assertEqual(split_period("平成７年～平成９年"), ("平成７年", "平成９年まで"))
        self.assertEqual(split_period("平成11年4月"), ("平成11年4月", None))

    def test_activity_text(self):
        a = {"title": "志摩町民大学講師", "date_raw": "平成11年4月"}
        self.assertEqual(activity_text(a, ident), ("平成11年4月", "志摩町民大学講師"))
        a = {"title": "委員", "date_raw": "平成７年～平成９年"}
        self.assertEqual(activity_text(a, ident), ("平成７年", "委員（平成９年まで）"))

    def test_society_text(self):
        self.assertEqual(society_text({"name": "CIEC", "type": "会員", "end_raw": ""}, ident), "CIEC（現在に至る）")
        self.assertEqual(society_text({"name": "日本教育心理学会", "type": "会員", "end_raw": "令和8年3月"}, ident),
                         "日本教育心理学会（令和8年3月まで）")
        self.assertEqual(society_text({"name": "日本教授学習心理学会", "type": "発起人", "end_raw": ""}, ident),
                         "日本教授学習心理学会\u3000発起人")
        self.assertEqual(society_text({"name": "日本教授学習心理学会", "type": "理事", "end_raw": "令和3年3月"}, ident),
                         "日本教授学習心理学会\u3000理事（令和3年3月まで）")

    def test_age_and_emergency(self):
        self.assertEqual(full_age(datetime.date(1960, 5, 16), datetime.date(2026, 5, 15)), 65)
        self.assertEqual(full_age(datetime.date(1960, 5, 16), datetime.date(2026, 5, 16)), 66)
        self.assertEqual(split_emergency("山田 美代子 052-123-4567"), ("山田 美代子", "052-123-4567"))
        self.assertEqual(split_emergency("山田 美代子"), ("山田 美代子", ""))


class TestCourses(unittest.TestCase):
    def _t(self, fac, name, s=(2007, 4), e=(2026, 3)):
        return {"institution": "九州大学", "faculty": fac, "name": name, "start_ym": s, "end_ym": e}

    def test_single_faculty_has_no_prefix(self):
        c = {"institution": "九州大学", "start_ym": (1998, 4), "end_ym": (2000, 3)}
        t = [self._t("大学院人間環境学研究科", "教育情報工学", (1998, 4), (2000, 3)),
             self._t("大学院人間環境学研究科", "教育技術論", (1998, 4), (2000, 3))]
        self.assertEqual(group_courses(c, t), ["\u3000教育情報工学、教育技術論"])

    def test_multiple_faculties_have_prefix(self):
        c = {"institution": "九州大学", "start_ym": (2007, 4), "end_ym": (2026, 3)}
        t = [self._t("教育学部", "人間開発論"), self._t("基幹教育", "教育基礎学入門")]
        self.assertEqual(group_courses(c, t), ["\u3000教育学部\u3000人間開発論", "\u3000基幹教育\u3000教育基礎学入門"])

    def test_other_period_is_excluded(self):
        c = {"institution": "九州大学", "start_ym": (1998, 4), "end_ym": (2000, 3)}
        self.assertEqual(group_courses(c, [self._t("教育学部", "人間開発論")]), [])


class TestWorkbook(unittest.TestCase):
    def _data(self):
        return {
            "person": {"name": "山田 太郎", "kana": "ヤマダ タロウ", "birth_date": datetime.date(1960, 5, 16),
                       "nationality": "日本", "gender": "男"},
            "education": [{"institution": "東北大学", "faculty": "教育学部", "department": "教育心理学科",
                           "event_type": "卒業", "date_raw": "昭和59年3月", "order": 0}],
            "qualifications": [{"name": "免許状", "date_raw": "昭和59年3月", "order": 0}],
            "careers": [{"institution": "九州大学", "position": "准教授", "department": "研究院",
                         "start_raw": "平成19年4月", "end_raw": "令和8年3月31日", "remarks": "定年退職",
                         "start_ym": (2007, 4), "end_ym": (2026, 3)}],
            "teachings": [{"institution": "九州大学", "faculty": "教育学部", "name": "人間開発論",
                           "start_ym": (2007, 4), "end_ym": (2026, 3)}],
            "societies": [{"name": "CIEC", "type": "会員", "start_raw": "平成8年8月", "end_raw": "", "order": 0}],
            "activities": [], "awards": [],
        }

    def _col(self, ws, col):
        return [ws.cell(r, col).value for r in range(1, ws.max_row + 1)]

    def test_seireki(self):
        ws = build_workbook(self._data(), today=datetime.date(2026, 11, 26), era="seireki").active
        a, b = self._col(ws, 1), self._col(ws, 2)
        self.assertIn("1984年3月", a)
        self.assertIn("2007年4月", a)
        self.assertIn("九州大学\u3000准教授\u3000研究院（2026年3月まで）", b)
        self.assertIn("九州大学\u3000定年退職", b)
        self.assertIn("1996年8月", a)
        self.assertEqual(ws.cell(6, 8).value.strip(), "1960年 5月 16日\u3000（満66歳）")
        self.assertEqual(ws.cell(8, 2).value, "")        # 日本国籍は空欄

    def test_wareki(self):
        ws = build_workbook(self._data(), today=datetime.date(2026, 11, 26), era="wareki").active
        a = self._col(ws, 1)
        self.assertIn("昭和59年3月", a)
        self.assertIn("平成8年8月", a)
        self.assertIn("昭和35年 5月 16日", ws.cell(6, 8).value)

    def test_empty_data_does_not_fail(self):
        build_workbook({"person": {"name": "山田 太郎"}}, today=datetime.date(2026, 11, 26))


if __name__ == "__main__":
    unittest.main()

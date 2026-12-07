# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""教育研究業績書の出力（DBに触れない部分）のテスト。"""
import datetime
import unittest

from openpyxl.cell.rich_text import CellRichText

from app.services.export_gyosekisho import (
    build_workbook,
    coauthor_pieces,
    date_sort_key,
    format_year_month,
    grant_key,
    grant_organization,
    grant_summary,
    publication_text,
    summary_pieces,
    title_text,
)


def _text(pieces):
    return "".join(t for t, _ in pieces)


class TestDates(unittest.TestCase):
    def test_format_year_month(self):
        self.assertEqual(format_year_month("令和８年３月31日"), "令和8年3月")
        self.assertEqual(format_year_month("令和8年9月1日"), "令和8年9月")
        self.assertEqual(format_year_month("平成７年～平成９年"), "平成7年～平成9年")
        self.assertEqual(format_year_month("平成３年８月（平成５年３月31日まで）"), "平成3年8月（平成5年3月まで）")
        self.assertEqual(format_year_month("印刷中"), "印刷中")
        self.assertEqual(format_year_month(None), "")

    def test_sort_key_order(self):
        texts = ["平成2年9月", "昭和63年12月", "平成元年11月", "令和8年3月31日", "印刷中", "平成2年7月"]
        got = sorted(texts, key=date_sort_key)
        self.assertEqual(got, ["昭和63年12月", "平成元年11月", "平成2年7月", "平成2年9月", "令和8年3月31日", "印刷中"])


class TestGrants(unittest.TestCase):
    def test_sort_key_for_fiscal_years(self):
        self.assertLess(date_sort_key("1998–1999年度"), date_sort_key("2005–2007年度"))

    def test_grant_key(self):
        self.assertEqual(grant_key("科学研究費補助金（基盤研究C）"), "kakenhi")
        self.assertEqual(grant_key("共同研究"), "joint")
        self.assertEqual(grant_key("受託研究"), "commissioned")
        self.assertEqual(grant_key("寄附金"), "donation")
        self.assertEqual(grant_key("その他"), "other")

    def test_organization_falls_back_to_grant_type(self):
        g = {"grant_type": "科学研究費補助金（基盤研究C）"}
        self.assertEqual(grant_organization(g), "科学研究費補助金（基盤研究C）")

    def test_summary(self):
        g = {"grant_type": "科学研究費補助金（基盤研究C）", "number": "17592228",
             "members": [{"name": "石田智恵美", "role": "研究代表者"}]}
        self.assertEqual(grant_summary(g), "課題番号：17592228\n共同研究者：石田智恵美（研究代表者）")


class TestStrings(unittest.TestCase):
    def test_single_author_has_no_coauthor_line(self):
        self.assertEqual(coauthor_pieces([{"name": "山田太郎"}], "山田 太郎"), [])

    def test_coauthors_underline_own_name(self):
        authors = [{"name": "伊藤剛和"}, {"name": "永野和男"}, {"name": "山田太郎"}]
        pieces = coauthor_pieces(authors, "山田 太郎")
        self.assertEqual(_text(pieces), "(共著者：伊藤剛和、永野和男、山田太郎)")
        self.assertEqual([t for t, ul in pieces if ul], ["山田太郎"])

    def test_editors_and_hoka(self):
        authors = [
            {"name": "新谷恭明", "role": "編著"},
            {"name": "折田悦郎", "role": "編著"},
            {"name": "山田太郎"},
        ]
        self.assertEqual(_text(coauthor_pieces(authors, "山田 太郎")), "(共著者：新谷恭明・折田悦郎編著、山田太郎ほか)")

    def test_contribution_not_duplicated(self):
        item = {"abstract": "第10章を担当した。要旨。", "contribution": "第10章を担当した。"}
        self.assertEqual(_text(summary_pieces(item, "山田 太郎")), "第10章を担当した。要旨。")

    def test_contribution_appended_when_absent(self):
        item = {"abstract": "要旨。", "contribution": "（共同研究につき本人担当部分抽出不可能）",
                "authors": [{"name": "A"}, {"name": "山田太郎"}]}
        self.assertEqual(
            _text(summary_pieces(item, "山田 太郎")),
            "要旨。\n（共同研究につき本人担当部分抽出不可能）\n(共著者：A、山田太郎)",
        )

    def test_publication_text_prefers_remarks(self):
        self.assertEqual(publication_text({"remarks": "コレール社\nA5判 189頁", "publisher": "x"}), "コレール社\nA5判 189頁")
        self.assertEqual(publication_text({"journal_name": "誌", "volume": "3", "issue": "2", "pages": "1-9"}), "誌,Vol.3,No.2,pp.1-9")

    def test_title_peer_reviewed(self):
        self.assertEqual(title_text({"title": "題名", "peer_reviewed": 1}), "題名（査読付）")
        self.assertEqual(title_text({"title": "題名（査読付）", "peer_reviewed": 1}), "題名（査読付）")


class TestWorkbook(unittest.TestCase):
    def _data(self):
        return {
            "researcher": {"name": "山田 太郎", "field": "教育工学", "keywords": "知識の構造化"},
            "education": {"E01": [{"id": 1, "title": "実践A", "date_raw": "平成20年4月〜現在に至る", "description": "概要A"}]},
            "qualifications": [{"id": 1, "title": "免許状", "date_raw": "昭和59年３月"}],
            "achievements": {
                "PAPER": [
                    {"id": 3, "title": "印刷中の論文", "date_raw": "印刷中", "single": 0, "abstract": "要旨3",
                     "authors": [{"name": "A"}, {"name": "山田太郎"}]},
                    {"id": 2, "title": "新しい論文", "date_raw": "令和8年3月31日", "single": 1, "abstract": "要旨2"},
                    {"id": 1, "title": "古い論文", "date_raw": "昭和63年7月", "single": 0, "abstract": "要旨1"},
                ],
                "PUBLICATION": [{"id": 4, "title": "出版物X", "date_raw": "平成10年9月", "single": 1}],
            },
            "social": {"public": [{"id": 5, "title": "委員会", "date_raw": "平成３年８月（平成５年３月31日まで）"}]},
        }

    def _find(self, ws, text):
        for row in ws.iter_rows():
            for c in row:
                if c.value is not None and str(c.value).startswith(text):
                    return c
        self.fail(f"{text!r} が見つかりません")

    def test_build(self):
        wb = build_workbook(self._data(), today=datetime.date(2026, 11, 26))
        ws = wb.active
        self.assertEqual(self._find(ws, "氏名").value.split("　")[2], "山田")
        self.assertEqual(self._find(ws, "　　2026年").value.strip(), "2026年 11月 26日")
        # 発表順の通し番号（古い順、印刷中は末尾）
        a = self._find(ws, "1.古い論文")
        self.assertEqual(ws.cell(a.row + 1, 1).value, "2.新しい論文")
        self.assertEqual(ws.cell(a.row + 2, 1).value, "3.印刷中の論文")
        self.assertEqual(ws.cell(a.row + 1, 3).value, "令和8年3月")
        self.assertEqual(ws.cell(a.row, 2).value, "共著")
        self.assertEqual(ws.cell(a.row + 1, 2).value, "単著")
        # 共著者の本人名に下線（リッチテキスト）
        self.assertIsInstance(ws.cell(a.row + 2, 5).value, CellRichText)
        # 出版物とその他の見出し
        self._find(ws, "出版物")
        self._find(ws, "公的貢献")
        self._find(ws, "委員会")

    def test_grants_block(self):
        data = self._data()
        data["grants"] = [
            {"id": 2, "title": "新しい研究", "grant_type": "科学研究費補助金（基盤研究C）", "role": "研究分担者", "date_raw": "2005–2007年度", "number": "17592228"},
            {"id": 1, "title": "古い研究", "grant_type": "科学研究費補助金（基盤研究B）", "role": "研究代表者", "date_raw": "1998–1999年度"},
        ]
        ws = build_workbook(data, today=datetime.date(2026, 11, 26)).active
        a = self._find(ws, "1.古い研究")
        self.assertEqual(ws.cell(a.row, 2).value, "代表者")
        self.assertEqual(ws.cell(a.row + 1, 1).value, "2.新しい研究")
        self.assertEqual(ws.cell(a.row + 1, 2).value, "分担者")
        self.assertEqual(ws.cell(a.row + 1, 4).value, "2005–2007年度")
        self.assertIn("課題番号：17592228", ws.cell(a.row + 1, 5).value)

    def test_era_seireki(self):
        ws = build_workbook(self._data(), today=datetime.date(2026, 11, 26), era="seireki").active
        a = self._find(ws, "1.古い論文")
        self.assertEqual(ws.cell(a.row, 3).value, "1988年7月")
        build_workbook(self._data(), today=datetime.date(2026, 11, 26), era="wareki")  # 後続のテストへ影響しない

    def test_empty_sections_do_not_fail(self):
        data = {"researcher": {"name": "山田 太郎"}}
        build_workbook(data, today=datetime.date(2026, 11, 26))


if __name__ == "__main__":
    unittest.main()

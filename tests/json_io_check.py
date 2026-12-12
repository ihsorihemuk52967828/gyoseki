# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""JSON入出力（v0.3.0 第0段階）を、別プロセスで確認する（tests/test_json_io.py から実行）。"""
import csv
import io
import json

from app import create_app
from app.extensions import db
from app.models import Achievement, Researcher
from app.services import csv_io
from app.services import csv_records as rcsv
from app.services import json_io as jsvc
from app.services import records as rec


def build_csv(spec, rows):
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(rcsv.headers_for(spec))
    for row in rows:
        writer.writerow([row.get(h, "") for h in rcsv.headers_for(spec)])
    return buf.getvalue()


def build_ach_csv(rows):
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(csv_io.HEADERS)
    for row in rows:
        writer.writerow([row.get(h, "") for h in csv_io.HEADERS])
    return buf.getvalue()


RECORD_SAMPLES = {
    "career": [
        {"機関": "○○大学", "部局": "教育学部", "職名": "教授",
         "開始（原表記）": "平成19年4月", "開始日": "2007-04",
         "終了（原表記）": "令和8年3月", "終了日": "2026-03"},
    ],
    "education": [
        {"学校": "○○大学", "学部": "教育学部", "区分": "卒業",
         "日付（原表記）": "昭和59年3月", "日付": "1984-03"},
    ],
    "qualifications": [
        {"資格・免許の名称": "中学校教諭一級普通免許状",
         "取得（原表記）": "昭和59年3月", "取得日": "1984-03", "発行者": "東京都教育委員会"},
    ],
    "societies": [
        {"学会・団体名": "○○学会", "区分": "正会員", "入会日": "1990-04"},
    ],
    "teaching": [
        {"機関": "○○大学", "学部": "教育学部", "授業名": "教育心理学",
         "開始日": "2007-04", "終了日": "2026-03"},
    ],
    "social": [
        {"分類": "公的貢献（公的審議会・委員会等）", "題名・活動名": "○○市教育委員会委員",
         "日付（原表記）": "平成20年5月", "開始日": "2008-05"},
    ],
    "education_activity": [
        {"分類": "E01; E03", "題名・活動名": "教育方法の実践",
         "日付（原表記）": "平成12年4月", "開始日": "2000-04"},
    ],
    "grants": [
        {"種類・種目": "科学研究費補助金（基盤研究C）", "研究テーマ": "○○の研究",
         "代表者・分担者の別": "代表者", "期間（原表記）": "2005–2007年度",
         "開始日": "2005-04", "終了日": "2008-03", "金額": "1,200,000", "金額の単位": "円",
         "共同研究者": "佐藤 花子（分担者）; 田中 一郎"},
    ],
}

ACH_SAMPLES = [
    {"分類": "著書", "題名": "教育心理学の基礎", "日付表示": "2020年4月",
     "著者": "山田 太郎; 佐藤 花子", "本人担当部分": "第1章", "出版社・発行元": "○○出版", "ISBN": "9784000000000"},
    {"分類": "学術論文", "題名": "学習方略の研究", "日付表示": "2021年9月",
     "著者": "山田 太郎", "査読": "有", "公開": "公開", "雑誌名": "教育心理学研究", "巻": "69", "ページ": "1-12"},
]

app = create_app()
with app.app_context():
    researcher = Researcher(name_ja="山田 太郎")
    other = Researcher(name_ja="鈴木 次郎")
    db.session.add_all([researcher, other])
    db.session.commit()

    # 業績と記録を用意する（CSV取り込みと同じ経路で作る）
    areport = csv_io.parse(build_ach_csv(ACH_SAMPLES), researcher)
    assert areport["summary"]["errors"] == 0, areport["rows"]
    assert csv_io.commit(areport, researcher, None)["imported"] == 2
    for slug, sample_rows in RECORD_SAMPLES.items():
        spec = rec.get_spec(slug)
        report = rcsv.parse(spec, build_csv(spec, sample_rows), researcher)
        assert report["summary"]["errors"] == 0, (slug, report["rows"])
        assert rcsv.commit(report, spec, researcher, None)["imported"] == len(sample_rows)
    total_records = sum(len(v) for v in RECORD_SAMPLES.values())

    # 書き出し：業績2件＋記録全種類が入っている
    data = jsvc.export_data(researcher)
    assert data["app"] == "gyoseki" and data["format_version"] == 1
    assert len(data["achievements"]) == 2
    assert sum(len(v) for v in data["records"].values()) == total_records
    book = data["achievements"][0]
    assert book["detail"]["isbn"] == "9784000000000"
    assert [a["name"] for a in book["authors"]] == ["山田 太郎", "佐藤 花子"]
    assert book["authors"][0]["contribution"] == "第1章"
    grant = data["records"]["grants"][0]
    assert grant["amount"] == "1200000.00", grant
    assert grant["members"][0] == {"name": "佐藤 花子", "role": "分担者"}
    assert data["records"]["social"][0]["category"] == "S01"
    assert data["records"]["education_activity"][0]["categories"] == ["E01", "E03"]
    text = jsvc.export_json(researcher)
    json.loads(text)

    # 往復：別の研究者が取り込むと、件数がそろう
    report = jsvc.parse(text, other)
    assert report["fatal"] is None
    assert report["summary"]["errors"] == 0, report["rows"]
    assert report["summary"]["duplicates"] == 0, report["summary"]
    result = jsvc.commit(report, other, None)
    assert result["imported"] == 2 + total_records, result
    assert db.session.execute(
        db.select(db.func.count()).select_from(Achievement)
        .where(Achievement.researcher_id == other.researcher_id)).scalar() == 2

    # 重複：同じJSONは既定で全て飛ばす
    report2 = jsvc.parse(text, researcher)
    assert report2["summary"]["duplicates"] == 2 + total_records, report2["summary"]
    assert jsvc.commit(report2, researcher, None)["imported"] == 0

    # 形式の誤り
    assert jsvc.parse("{not json", researcher)["fatal"] is not None
    assert jsvc.parse('{"app": "other"}', researcher)["fatal"] is not None
    assert jsvc.parse('{"app": "gyoseki", "format_version": 99}', researcher)["fatal"] is not None

print("OK")

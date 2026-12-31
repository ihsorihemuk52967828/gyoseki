# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""記録系CSV入出力（第2段階）を、別プロセスで確認する（tests/test_csv_records.py から実行）。"""
import csv
import io
from datetime import date
from decimal import Decimal

from app import create_app
from app.extensions import db
from app.models import Researcher
from app.services import csv_records as rsvc
from app.services import records as rec


def build_csv(spec, rows):
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(rsvc.headers_for(spec))
    for row in rows:
        writer.writerow([row.get(h, "") for h in rsvc.headers_for(spec)])
    return buf.getvalue()


SAMPLES = {
    "career": [
        {"機関": "○○大学", "部局": "教育学部", "職名": "教授",
         "開始（原表記）": "平成19年4月", "開始日": "2007-04",
         "終了（原表記）": "令和8年3月", "終了日": "2026-03"},
        {"機関": "△△大学", "職名": "講師", "開始日": "2000-04-01", "終了日": "2007-03-31"},
    ],
    "education": [
        {"学校": "○○大学", "学部": "教育学部", "区分": "卒業",
         "日付（原表記）": "昭和59年3月", "日付": "1984-03"},
        {"学校": "○○大学大学院", "区分": "入学", "日付": "1984-04"},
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
        {"分類": "S02", "題名・活動名": "公開講座の講師", "開始日": "2010-10-01"},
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

app = create_app()
with app.app_context():
    researcher = Researcher(name_ja="山田 太郎")
    other = Researcher(name_ja="鈴木 次郎")
    db.session.add_all([researcher, other])
    db.session.commit()

    for slug, sample_rows in SAMPLES.items():
        spec = rec.get_spec(slug)
        assert spec is not None, slug
        text = build_csv(spec, sample_rows)

        # テンプレート
        template = rsvc.template_csv(spec)
        assert template.splitlines()[0].split(",")[0] == rsvc.headers_for(spec)[0]

        # プレビュー→確定
        report = rsvc.parse(spec, text, researcher)
        assert report["fatal"] is None, (slug, report["fatal"])
        assert report["summary"]["errors"] == 0, (slug, report["rows"])
        assert report["summary"]["ok"] == len(sample_rows), (slug, report["summary"])
        result = rsvc.commit(report, spec, researcher, None)
        assert result["imported"] == len(sample_rows), (slug, result)
        assert rec.count_all(spec, researcher.researcher_id) == len(sample_rows), slug

        # 重複：同じCSVは既定で全て飛ばす
        report2 = rsvc.parse(spec, text, researcher)
        assert report2["summary"]["duplicates"] == len(sample_rows), (slug, report2["summary"])
        result2 = rsvc.commit(report2, spec, researcher, None)
        assert result2["imported"] == 0, (slug, result2)

        # 往復：書き出しを別の研究者が取り込める
        exported = rsvc.export_csv(spec, researcher)
        report3 = rsvc.parse(spec, exported, other)
        assert report3["summary"]["errors"] == 0, (slug, report3["rows"])
        assert report3["summary"]["duplicates"] == 0, (slug, report3["summary"])
        result3 = rsvc.commit(report3, spec, other, None)
        assert result3["imported"] == len(sample_rows), (slug, result3)

    # --- 個別の確認 ---
    # 経歴：年月のみの日付が、開始=1日・終了=月末日に補完される
    career = rec.get_spec("career")
    row = db.session.execute(
        db.select(career.model).where(career.model.researcher_id == researcher.researcher_id)
        .order_by(career.model.career_id)).scalars().first()
    assert row.start_date == date(2007, 4, 1) and row.end_date == date(2026, 3, 31), row

    # 学歴：区分で日が決まる（卒業=月末日、入学=1日）
    edu = rec.get_spec("education")
    erows = db.session.execute(
        db.select(edu.model).where(edu.model.researcher_id == researcher.researcher_id)
        .order_by(edu.model.education_id)).scalars().all()
    assert erows[0].event_date == date(1984, 3, 31) and erows[1].event_date == date(1984, 4, 1), erows

    # 社会貢献：分類名とコードの両方が、同じ分類に解決される
    social = rec.get_spec("social")
    srows = db.session.execute(
        db.select(social.model).where(social.model.researcher_id == researcher.researcher_id)
        .order_by(social.model.social_activity_id)).scalars().all()
    assert srows[0].category_id == 1 and srows[1].category_id == 2, srows

    # 教育活動：分類が2つリンクされる
    ea = rec.get_spec("education_activity")
    act = db.session.execute(
        db.select(ea.model).where(ea.model.researcher_id == researcher.researcher_id)).scalar_one()
    assert len(act.category_links) == 2, act.category_links

    # 研究助成：金額と共同研究者（役割つき・なし）
    grants = rec.get_spec("grants")
    grant = db.session.execute(
        db.select(grants.model).where(grants.model.researcher_id == researcher.researcher_id)).scalar_one()
    assert grant.amount == Decimal("1200000.00"), grant.amount
    members = rec.child_rows(grants.children[0], grant, grants)
    assert [(m.person_name, m.member_role) for m in members] == [
        ("佐藤 花子", "分担者"), ("田中 一郎", None)], members

    # エラー行：必須の機関が無い経歴は取り込まれない
    bad = build_csv(career, [{"職名": "教授", "開始日": "2007-04-01"}])
    breport = rsvc.parse(career, bad, researcher)
    assert breport["summary"]["errors"] == 1
    assert rsvc.commit(breport, career, researcher, None)["imported"] == 0

print("OK")

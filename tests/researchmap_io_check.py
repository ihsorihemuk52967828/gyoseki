# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""researchmap連携（v0.3.0 第1〜第3段階）を、別プロセスで確認する（tests/test_researchmap_io.py から実行）。"""
import json
from datetime import date

from app import create_app
from app.extensions import db
from app.models import Achievement, Researcher
from app.services import records as rec
from app.services import researchmap_io as rmsvc

ACH_SAMPLES = [
    {
        "@type": "published_papers",
        "paper_title": {"ja": "学習方略の研究", "en": "A Study of Learning Strategies"},
        "authors": {"ja": [{"name": "山田 太郎", "authorship": ["lead_author"]},
                           {"name": "佐藤 花子"}],
                    "en": [{"name": "Taro Yamada"}, {"name": "Hanako Sato"}]},
        "description": "学習方略についての研究。",
        "publisher": {"ja": "○○学会"},
        "publication_date": "2021-09-01",
        "publication_name": {"ja": "教育心理学研究"},
        "volume": "69", "number": "2",
        "starting_page": "1", "ending_page": "12",
        "languages": ["jpn"], "referee": True,
        "identifiers": [{"type": "doi", "value": "10.0000/example"}],
        "display": "disclosed",
    },
    {
        "@type": "presentations",
        "presentation_title": {"ja": "授業デザインの発表"},
        "presenters": {"ja": [{"name": "山田 太郎"}]},
        "event": {"ja": "○○学会第○回大会"},
        "publication_date": "2022-10-15",
        "from_event_date": "2022-10-15", "to_event_date": "2022-10-16",
        "languages": ["jpn"],
        "display": "closed",
    },
    {
        "@type": "books_etc",
        "book_title": {"ja": "教育心理学の基礎"},
        "book_owner_role": "single_author",
        "authors": {"ja": [{"name": "山田 太郎"}]},
        "publisher": {"ja": "○○出版"},
        "publication_date": "2020-04",
        "total_page_count": "250",
        "identifiers": [{"type": "isbn", "value": "9784000000000"}],
        "display": "disclosed",
    },
    {
        "@type": "misc",
        "paper_title": {"ja": "○○に関する調査報告"},
        "authors": {"ja": [{"name": "山田 太郎"}]},
        "publication_date": "2019-03-31",
        "published_paper_type": "research_report",
        "display": "disclosed",
    },
    {
        "@type": "awards",
        "award_name": {"ja": "○○学会賞"},
        "association": {"ja": "○○学会"},
        "award_date": "2018-05",
        "winners": {"ja": [{"name": "山田 太郎"}]},
        "display": "disclosed",
    },
    {
        "@type": "committee_memberships",
        "committee_name": {"ja": "○○委員"},
        "from_date": "2020-04",
    },
]

RECORD_SAMPLES = [
    {
        "@type": "research_experience",
        "affiliation": {"ja": "○○大学"},
        "section": {"ja": "教育学部"},
        "job": {"ja": "教授"},
        "from_date": "2007-04", "to_date": "2026-03",
        "display": "disclosed",
    },
    {
        "@type": "education",
        "school_name": {"ja": "○○大学"},
        "faculty": {"ja": "教育学部"},
        "from_date": "1980-04", "to_date": "1984-03",
        "display": "disclosed",
    },
    {
        "@type": "association_memberships",
        "association_name": {"ja": "○○学会"},
        "from_date": "1990-04", "to_date": "9999",
        "display": "disclosed",
    },
    {
        "@type": "teaching_experience",
        "teaching_title": {"ja": "教育心理学"},
        "institution": {"ja": "○○大学"},
        "from_date": "2007-04", "to_date": "2026-03",
        "display": "disclosed",
    },
    {
        "@type": "research_projects",
        "research_project_title": {"ja": "○○の研究"},
        "research_category": "科学研究費補助金（基盤研究C）",
        "investigators": {"ja": [{"name": "山田 太郎", "role": "principal_investigator"},
                                 {"name": "佐藤 花子", "role": "coinvestigator"}]},
        "offering_institution": "日本学術振興会",
        "from_date": "2005-04", "to_date": "2008-03",
        "total_amount": 1200000,
        "display": "disclosed",
    },
]

app = create_app()
with app.app_context():
    researcher = Researcher(name_ja="山田 太郎")
    db.session.add(researcher)
    db.session.commit()

    # ---- 第1段階：業績の取り込み（JSONL）
    jsonl = "\n".join(json.dumps(s, ensure_ascii=False) for s in ACH_SAMPLES)
    report = rmsvc.parse(jsonl, researcher)
    assert report["fatal"] is None, report["fatal"]
    assert report["summary"]["total"] == 6, report["summary"]
    assert report["summary"]["unsupported"] == 1, report["summary"]
    assert report["summary"]["errors"] == 0, report["rows"]
    assert report["summary"]["ok"] == 5, report["summary"]
    assert any("著者区分" in w for w in report["warnings"]), report["warnings"]
    result = rmsvc.commit(report, researcher, None)
    assert result["imported"] == 5, result
    assert result["skipped_unsupported"] == 1, result

    rows = db.session.execute(
        db.select(Achievement).where(Achievement.researcher_id == researcher.researcher_id)
    ).scalars().all()
    assert len(rows) == 5
    by_title = {a.title: a for a in rows}

    paper = by_title["学習方略の研究"]
    assert paper.achievement_type == "PAPER", paper.achievement_type
    assert paper.title_en == "A Study of Learning Strategies"
    assert paper.detail.journal_name == "教育心理学研究"
    assert paper.detail.pages == "1-12"
    assert paper.detail.doi == "10.0000/example"
    assert bool(paper.peer_reviewed) is True
    assert bool(paper.is_public) is True
    assert [x.author_name_display for x in paper.authors] == ["山田 太郎", "佐藤 花子"]

    pres = by_title["授業デザインの発表"]
    assert pres.achievement_type == "PRESENTATION"
    assert pres.detail.conference_name == "○○学会第○回大会"
    assert bool(pres.is_public) is False
    assert "開催日" in (pres.detail.remarks or "")

    book = by_title["教育心理学の基礎"]
    assert book.achievement_type == "BOOK"
    assert book.detail.isbn == "9784000000000"
    assert book.authors[0].contribution == "単著", book.authors[0].contribution
    assert "総ページ数" in (book.detail.remarks or "")

    assert by_title["○○に関する調査報告"].achievement_type == "REPORT"

    award = by_title["○○学会賞"]
    assert award.achievement_type == "AWARD", award.achievement_type
    assert award.detail.publisher == "○○学会"

    # 重複：同じ内容は既定で飛ばす
    report2 = rmsvc.parse(jsonl, researcher)
    assert report2["summary"]["duplicates"] == 5, report2["summary"]
    assert rmsvc.commit(report2, researcher, None)["imported"] == 0

    # ---- 第3段階：記録系の取り込み（JSON配列）
    rtext = json.dumps(RECORD_SAMPLES, ensure_ascii=False)
    rreport = rmsvc.parse(rtext, researcher)
    assert rreport["fatal"] is None
    assert rreport["summary"]["total"] == 5, rreport["summary"]
    assert rreport["summary"]["errors"] == 0, rreport["rows"]
    assert rmsvc.commit(rreport, researcher, None)["imported"] == 5

    def record_rows(slug):
        spec = rec.get_spec(slug)
        return db.session.execute(
            db.select(spec.model).where(spec.model.researcher_id == researcher.researcher_id)
        ).scalars().all()

    career = record_rows("career")
    assert len(career) == 1
    assert career[0].position == "教授"
    assert career[0].start_date == date(2007, 4, 1)
    assert career[0].end_date == date(2026, 3, 31)

    education = record_rows("education")
    assert len(education) == 1
    assert education[0].event_type == "卒業", education[0].event_type
    assert education[0].event_date == date(1984, 3, 31)

    societies = record_rows("societies")
    assert len(societies) == 1
    assert societies[0].end_date is None

    assert len(record_rows("teaching")) == 1

    grants = record_rows("grants")
    assert len(grants) == 1
    assert grants[0].role == "代表者", grants[0].role
    assert str(grants[0].amount) in ("1200000", "1200000.00"), grants[0].amount
    spec = rec.get_spec("grants")
    members = rec.child_rows(spec.children[0], grants[0], spec)
    assert [m.person_name for m in members] == ["佐藤 花子"]
    assert members[0].member_role == "分担者"

    # 形式の誤り
    assert rmsvc.parse("これはJSONではありません", researcher)["fatal"] is not None
    assert rmsvc.parse("", researcher)["fatal"] is not None

    # 日付の変換（第2段階）
    assert rmsvc._to_iso_date("2021-09-01") == "2021-09-01"
    assert rmsvc._to_iso_date("2021-09") == "2021-09"
    assert rmsvc._to_iso_date("2021") == "2021"
    assert rmsvc._to_iso_date("2021年9月1日") == "2021-09-01"
    assert rmsvc._to_iso_date("2020年4月") == "2020-04"
    assert rmsvc._to_iso_date("令和7年4月") == "2025-04"
    assert rmsvc._to_iso_date("平成19年4月1日") == "2007-04-01"
    assert rmsvc._to_iso_date("昭和59年3月") == "1984-03"
    assert rmsvc._to_iso_date("令和元年5月") == "2019-05"
    assert rmsvc._to_iso_date("不明") is None
    assert rmsvc._to_iso_date("") is None

    # ---- 第2・第3段階：書き出し（業績5件＋記録5件）
    text, notes = rmsvc.export_jsonl(researcher)
    exported = [json.loads(line) for line in text.splitlines() if line.strip()]
    assert len(exported) == 10, len(exported)
    by_type = {}
    for r in exported:
        by_type.setdefault(r["@type"], []).append(r)
    assert set(by_type) == {"published_papers", "presentations", "books_etc", "misc",
                            "awards", "research_experience", "education",
                            "association_memberships", "teaching_experience",
                            "research_projects"}, set(by_type)
    epaper = by_type["published_papers"][0]
    assert epaper["publication_date"] == "2021-09-01"
    assert epaper["publication_name"] == {"ja": "教育心理学研究"}
    assert epaper["starting_page"] == "1" and epaper["ending_page"] == "12"
    assert epaper["referee"] is True
    assert epaper["display"] == "disclosed"
    assert by_type["presentations"][0]["display"] == "closed"
    assert by_type["books_etc"][0]["book_owner_role"] == "single_author"
    assert by_type["misc"][0]["published_paper_type"] == "research_report"
    assert by_type["awards"][0]["award_date"] == "2018-05"
    ecareer = by_type["research_experience"][0]
    assert ecareer["from_date"] == "2007-04" and ecareer["to_date"] == "2026-03"
    assert by_type["association_memberships"][0]["to_date"] == "9999"
    egrants = by_type["research_projects"][0]
    assert egrants["total_amount"] == 1200000

    # 往復：書き出したものを別の研究者が取り込むと、件数と分類がそろう
    other = Researcher(name_ja="鈴木 次郎")
    db.session.add(other)
    db.session.commit()
    report4 = rmsvc.parse(text, other)
    assert report4["fatal"] is None
    assert report4["summary"]["errors"] == 0, report4["rows"]
    assert rmsvc.commit(report4, other, None)["imported"] == 10
    types = db.session.execute(
        db.select(Achievement.achievement_type)
        .where(Achievement.researcher_id == other.researcher_id)).scalars().all()
    assert sorted(types) == ["AWARD", "BOOK", "PAPER", "PRESENTATION", "REPORT"], types
    for slug in ("career", "education", "societies", "teaching", "grants"):
        ospec = rec.get_spec(slug)
        count = db.session.execute(
            db.select(db.func.count()).select_from(ospec.model)
            .where(ospec.model.researcher_id == other.researcher_id)).scalar()
        assert count == 1, (slug, count)

print("OK")

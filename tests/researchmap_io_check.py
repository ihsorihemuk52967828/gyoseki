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

# 実データ形式（insert / merge の包み、架空値）。著書・研究課題・学歴と、
# 未対応種別（researchers / research_interests / research_areas）を含む。
WRAPPED_SAMPLES = [
    {
        "insert": {"type": "books_etc", "id": "0000000000000001",
                   "user_id": "0000000000000000"},
        "merge": {
            "book_title": {"ja": "架空の著書"},
            "authors": {"ja": [{"name": "山田 太郎"}]},
            "publisher": {"ja": "○○出版"},
            "publication_date": "2019-05",
            "total_page": "320",
            "languages": ["jpn"],
            "identifiers": {"isbn": ["9784000000001"],
                            "cinii_nc_id": ["BA00000001"]},
            "see_also": [{"label": "○○出版", "@id": "https://example.invalid/book"}],
            "display": "disclosed",
            "major_achievement": False,
        },
    },
    {
        "insert": {"type": "research_projects", "id": "0000000000000002",
                   "user_id": "0000000000000000"},
        "merge": {
            "research_project_title": {"ja": "架空の研究課題", "en": "A Fictional Project"},
            "investigators": {"ja": [{"name": "山田 太郎",
                                      "role": "principal_investigator"}]},
            "offer_organization": {"ja": "架空の助成機関", "en": "Fictional Agency"},
            "system_name": {"ja": "架空の制度"},
            "category": {"ja": "基盤研究(C)"},
            "institution_name": {"ja": "○○大学"},
            "from_date": "2020-04", "to_date": "2023-03",
            "overall_grant_amount": {"direct_cost": 3000000,
                                     "indirect_cost": 900000,
                                     "total_cost": 3900000},
            "description": {"ja": "架空の研究概要。"},
            "identifiers": {"grant_number": ["20K00000"]},
            "display": "disclosed",
            "major_achievement": False,
        },
    },
    {
        "insert": {"type": "education", "id": "0000000000000003",
                   "user_id": "0000000000000000"},
        "merge": {
            "affiliation": {"ja": "架空大学"},
            "department": {"ja": "架空研究科"},
            "course": {"ja": "架空専攻"},
            "to_date": "1990-03",
            "display": "disclosed",
            "major_achievement": False,
        },
    },
    {
        "insert": {"type": "researchers", "id": "0000000000000000"},
        "merge": {"display_name_kana": {"ja": "ヤマダ タロウ"}},
    },
    {
        "insert": {"type": "research_interests", "id": "0000000000000004",
                   "user_id": "0000000000000000"},
        "merge": {"keyword": {"ja": "架空のキーワード"}, "display": "disclosed"},
    },
    {
        "insert": {"type": "research_areas", "id": "0000000000000005",
                   "user_id": "0000000000000000"},
        "merge": {"research_field": {"ja": "架空の研究分野"}, "display": "disclosed"},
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
    # 実形式は insert / merge の包みで、@context と @type は付けない。
    # insert.id と insert.user_id も付けない。
    text, notes = rmsvc.export_jsonl(researcher)
    exported = [json.loads(line) for line in text.splitlines() if line.strip()]
    assert len(exported) == 9, len(exported)
    by_type = {}
    for r in exported:
        assert set(r) == {"insert", "merge"}, r
        assert set(r["insert"]) == {"type"}, r["insert"]
        assert "@type" not in r["merge"] and "@context" not in r["merge"], r["merge"]
        by_type.setdefault(r["insert"]["type"], []).append(r["merge"])
    assert set(by_type) == {"published_papers", "presentations", "books_etc", "misc",
                            "awards", "research_experience", "education",
                            "association_memberships", "teaching_experience"}, set(by_type)
    # 研究課題は書き出さない（類似判定で更新できないため）
    assert "research_projects" not in by_type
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
    assert "academic_society_name" in by_type["association_memberships"][0]
    assert "subject_name" in by_type["teaching_experience"][0]
    assert "institution_name" in by_type["teaching_experience"][0]
    assert epaper["identifiers"] == {"doi": ["10.0000/example"]}, epaper
    assert by_type["books_etc"][0]["identifiers"] == {"isbn": ["9784000000000"]}
    assert by_type["education"][0]["affiliation"] == {"ja": "○○大学"}
    assert "school_name" not in by_type["education"][0]

    # 往復：書き出したものを別の研究者が取り込むと、件数と分類がそろう
    other = Researcher(name_ja="鈴木 次郎")
    db.session.add(other)
    db.session.commit()
    report4 = rmsvc.parse(text, other)
    assert report4["fatal"] is None
    assert report4["summary"]["errors"] == 0, report4["rows"]
    assert rmsvc.commit(report4, other, None)["imported"] == 9
    types = db.session.execute(
        db.select(Achievement.achievement_type)
        .where(Achievement.researcher_id == other.researcher_id)).scalars().all()
    assert sorted(types) == ["AWARD", "BOOK", "PAPER", "PRESENTATION", "REPORT"], types
    for slug in ("career", "education", "societies", "teaching"):
        ospec = rec.get_spec(slug)
        count = db.session.execute(
            db.select(db.func.count()).select_from(ospec.model)
            .where(ospec.model.researcher_id == other.researcher_id)).scalar()
        assert count == 1, (slug, count)

    # ---- 実データ形式（insert / merge の包み）の取り込み
    wrapped = Researcher(name_ja="山田 太郎")
    db.session.add(wrapped)
    db.session.commit()
    wtext = "\n".join(json.dumps(s, ensure_ascii=False) for s in WRAPPED_SAMPLES)
    wreport = rmsvc.parse(wtext, wrapped)
    assert wreport["fatal"] is None, wreport["fatal"]
    assert wreport["summary"]["total"] == 6, wreport["summary"]
    assert wreport["summary"]["unsupported"] == 3, wreport["summary"]
    assert wreport["summary"]["errors"] == 0, wreport["rows"]
    assert wreport["summary"]["ok"] == 3, wreport["summary"]
    unsupported_types = sorted(r["unsupported"] for r in wreport["rows"]
                               if r["section"] == "unsupported")
    assert unsupported_types == ["research_areas", "research_interests",
                                 "researchers"], unsupported_types
    wresult = rmsvc.commit(wreport, wrapped, None)
    assert wresult["imported"] == 3, wresult
    assert wresult["skipped_unsupported"] == 3, wresult

    wbooks = db.session.execute(
        db.select(Achievement).where(Achievement.researcher_id == wrapped.researcher_id)
    ).scalars().all()
    assert len(wbooks) == 1
    assert wbooks[0].achievement_type == "BOOK"
    assert wbooks[0].detail.isbn == "9784000000001"
    assert "総ページ数：320" in (wbooks[0].detail.remarks or "")

    wspec = rec.get_spec("grants")
    wgrants = db.session.execute(
        db.select(wspec.model).where(wspec.model.researcher_id == wrapped.researcher_id)
    ).scalars().all()
    assert len(wgrants) == 1
    assert wgrants[0].grant_type == "基盤研究(C)", wgrants[0].grant_type
    assert wgrants[0].granting_organization == "架空の助成機関"
    assert wgrants[0].collaborating_organization == "○○大学"
    assert str(wgrants[0].amount) in ("3900000", "3900000.00"), wgrants[0].amount
    assert wgrants[0].grant_number == "20K00000", wgrants[0].grant_number
    assert "制度名：架空の制度" in (wgrants[0].description or ""), wgrants[0].description
    assert "架空の研究概要。" in (wgrants[0].description or "")

    espec = rec.get_spec("education")
    weducation = db.session.execute(
        db.select(espec.model).where(espec.model.researcher_id == wrapped.researcher_id)
    ).scalars().all()
    assert len(weducation) == 1
    assert weducation[0].institution == "架空大学"
    assert weducation[0].course == "架空専攻", weducation[0].course
    assert weducation[0].event_type == "卒業"
    assert weducation[0].event_date == date(1990, 3, 31)

print("OK")

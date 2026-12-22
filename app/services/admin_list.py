# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""管理画面用の業績一覧（非公開を含む全件）。

公開用の取得（publications.py）と同じ規則で、種別の正規化と、date_display
（和暦の原表記）からの年月の読み取りによる並べ替えを行う。DBには書き込まない。
"""
from sqlalchemy.orm import selectinload

from app.extensions import db
from app.models import Achievement, AchievementAuthor
from app.services.publications import normalize_type, sort_items, type_catalog
from app.services.wareki import parse_display_date


def list_achievements(*, type_code=None, public=None, keyword=None, order="desc", deleted=False,
                      researcher_id=None):
    """業績を、絞り込み・並べ替えて返す。deleted=True なら、削除済みだけを返す。

    public: "1"=公開のみ、"0"=非公開のみ、None=すべて
    """
    labels = dict(type_catalog())

    query = (
        db.select(Achievement)
        .options(selectinload(Achievement.authors).joinedload(AchievementAuthor.person))
        .where(Achievement.deleted_at.is_not(None) if deleted else Achievement.deleted_at.is_(None))
    )
    if researcher_id is not None:
        query = query.where(Achievement.researcher_id == researcher_id)
    achievements = db.session.execute(query).scalars().unique().all()

    rows = []
    for achievement in achievements:
        code = normalize_type(achievement.achievement_type)
        parsed = parse_display_date(achievement.date_display)
        year, month = parsed if parsed else (None, None)

        names = [
            author.author_name_display or (author.person.name_ja if author.person else "")
            for author in achievement.authors
        ]
        names = [name for name in names if name]

        row = {
            "id": achievement.achievement_id,
            "type": code,
            "type_label": labels.get(code, achievement.achievement_type),
            "title": achievement.title,
            "authors": "，".join(names),
            "date_display": achievement.date_display,
            "year": year,
            "month": month,
            "is_public": bool(achievement.is_public),
            "display_order": achievement.display_order,
        }

        if type_code and row["type"] != type_code:
            continue
        if public == "1" and not row["is_public"]:
            continue
        if public == "0" and row["is_public"]:
            continue
        if keyword:
            haystack = f"{row['title']} {row['authors']}".lower()
            if keyword.lower() not in haystack:
                continue

        rows.append(row)

    return sort_items(rows, order, tiebreak=lambda r: (r["display_order"], r["id"]))


def count_all(researcher_id=None):
    query = db.select(db.func.count()).select_from(Achievement).where(Achievement.deleted_at.is_(None))
    if researcher_id is not None:
        query = query.where(Achievement.researcher_id == researcher_id)
    return db.session.execute(query).scalar_one()

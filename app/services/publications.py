# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""公開用の業績データを取得・整形する。

公開の条件（すべて満たすものだけが外部に出る）:
  - 研究者: is_public = 1、is_active = 1、deleted_at が NULL
  - 業績  : is_public = 1、deleted_at が NULL
管理者のプレビューのみ、この条件を外して全件を返す。
"""
from sqlalchemy.orm import joinedload, selectinload

from app.extensions import db
from app.models import (
    Achievement,
    AchievementAuthor,
    AchievementCategory,
    Researcher,
)
from app.services.wareki import parse_display_date


# 分類マスターが空の場合の既定値（achievement_categories と同じコード）
FALLBACK_TYPES = [
    ("BOOK", "著書"),
    ("PAPER", "学術論文"),
    ("PRESENTATION", "口頭発表・研究発表資料"),
    ("REPORT", "報告書"),
    ("PUBLICATION", "出版物"),
    ("PATENT", "特許等"),
    ("AWARD", "受賞歴"),
    ("OTHER", "その他"),
]

# achievement_type が日本語名のままのデータにも対応する
LEGACY_TYPE_CODES = {
    "著書": "BOOK",
    "学術論文": "PAPER",
    "口頭発表・研究発表資料": "PRESENTATION",
    "報告書": "REPORT",
    "特許等": "PATENT",
    "受賞歴": "AWARD",
    "出版物": "PUBLICATION",
    "その他": "OTHER",
}


def _squash(name):
    """空白（全角を含む）を除いた表記。「山田 太郎」と「山田太郎」を同一視する。"""
    return "".join(str(name).split())


def normalize_type(value):
    if value is None:
        return None
    return LEGACY_TYPE_CODES.get(value, value)


def type_catalog():
    """[(コード, 名称), ...] を表示順で返す。"""
    rows = db.session.execute(
        db.select(AchievementCategory.category_code, AchievementCategory.category_name)
        .where(
            AchievementCategory.is_active == 1,
            AchievementCategory.parent_category_id.is_(None),
        )
        .order_by(AchievementCategory.display_order, AchievementCategory.category_id)
    ).all()

    if not rows:
        return list(FALLBACK_TYPES)

    return [(code, name) for code, name in rows]


def get_researcher(slug=None, preview=False):
    query = db.select(Researcher).where(Researcher.deleted_at.is_(None))

    if not preview:
        query = query.where(Researcher.is_public == 1, Researcher.is_active == 1)

    if slug:
        query = query.where(Researcher.profile_slug == slug)

    query = query.order_by(Researcher.researcher_id).limit(1)
    return db.session.execute(query).scalar_one_or_none()


def fetch_achievements(
    researcher,
    *,
    type_code=None,
    year_from=None,
    year_to=None,
    keyword=None,
    order="desc",
    preview=False,
):
    query = (
        db.select(Achievement)
        .options(
            joinedload(Achievement.detail),
            selectinload(Achievement.authors).joinedload(AchievementAuthor.person),
        )
        .where(
            Achievement.researcher_id == researcher.researcher_id,
            Achievement.deleted_at.is_(None),
        )
    )

    if not preview:
        query = query.where(Achievement.is_public == 1)

    achievements = db.session.execute(query).scalars().unique().all()

    items = []
    for achievement in achievements:
        item = to_public_dict(achievement, researcher)

        if type_code and item["type"] != type_code:
            continue
        if year_from and (item["year"] is None or item["year"] < year_from):
            continue
        if year_to and (item["year"] is None or item["year"] > year_to):
            continue
        if keyword and keyword.lower() not in item["search_text"]:
            continue

        item["_sort"] = (
            item["year"] if item["year"] is not None else 0,
            item["month"] or 0,
        )
        item["_order"] = (achievement.display_order, achievement.achievement_id)
        items.append(item)

    result = sort_items(items, order, tiebreak=lambda i: i["_order"])
    for item in result:
        item.pop("_sort", None)
        item.pop("_order", None)
    return result


def sort_items(items, order="desc", *, tiebreak):
    """年月の新しい順（order="asc" なら古い順）に並べる。

    date_display から読み取れた年月（year, month）で並べ、読み取れないものは
    常に末尾に置く。同じ年月の中は tiebreak（表示順・IDなど）に従う。
    """
    dated = [i for i in items if i["year"] is not None]
    undated = [i for i in items if i["year"] is None]
    dated.sort(key=tiebreak)
    dated.sort(key=lambda i: (i["year"], i["month"] or 0), reverse=(order != "asc"))
    undated.sort(key=tiebreak)
    return dated + undated


def group_by_type(items, catalog):
    names = dict(catalog)
    groups = []
    for code, name in catalog:
        members = [i for i in items if i["type"] == code]
        if members:
            groups.append({"code": code, "name": name, "items": members})

    # マスターにない種別のデータも落とさない
    known = set(names)
    leftovers = [i for i in items if i["type"] not in known]
    if leftovers:
        groups.append({"code": "UNKNOWN", "name": "その他", "items": leftovers})
    return groups


def to_public_dict(achievement, researcher):
    """外部に出してよい項目だけを取り出す。

    含めないもの: contribution（本人担当部分）、remarks（原資料メモ）、
    contribution_status、内部の公開フラグ・日時。
    """
    detail = achievement.detail
    type_code = normalize_type(achievement.achievement_type)

    authors = []
    for author in achievement.authors:
        name = author.author_name_display or (author.person.name_ja if author.person else None)
        if name:
            authors.append(
                {"name": name, "is_self": _squash(name) == _squash(researcher.name_ja)}
            )

    parsed = parse_display_date(achievement.date_display)
    year, month = parsed if parsed else (None, None)

    source = {
        "journal": detail.journal_name if detail else None,
        "conference": detail.conference_name if detail else None,
        "publisher": detail.publisher if detail else None,
        "volume": detail.volume if detail else None,
        "issue": detail.issue if detail else None,
        "pages": detail.pages if detail else None,
    }

    item = {
        "id": achievement.achievement_id,
        "type": type_code,
        "title": achievement.title,
        "subtitle": achievement.subtitle,
        "title_en": achievement.title_en,
        "authors": authors,
        "date_display": achievement.date_display,
        "year": year,
        "month": month,
        "source": source,
        "isbn": detail.isbn if detail else None,
        "doi": detail.doi if detail else None,
        "url": detail.url if detail else None,
        "peer_reviewed": (
            None if achievement.peer_reviewed is None else bool(achievement.peer_reviewed)
        ),
        "abstract": achievement.abstract,
    }

    # 書誌項目に分解できなかった業績は、原記載をそのまま出典欄に使う
    fallback = None
    if detail and not any(source.values()) and detail.remarks:
        fallback = " ".join(detail.remarks.split())
    item["source_fallback"] = fallback

    item["citation"] = build_citation(item)
    item["search_text"] = " ".join(
        filter(
            None,
            [
                achievement.title,
                achievement.subtitle,
                achievement.title_en,
                " ".join(a["name"] for a in authors),
                source["journal"],
                source["conference"],
                source["publisher"],
                fallback,
            ],
        )
    ).lower()
    return item


def build_citation(item):
    authors = "，".join(a["name"] for a in item["authors"])
    head = authors
    if item["date_display"]:
        head += f"（{item['date_display']}）"

    title = item["title"]
    if item["subtitle"]:
        title += f" ― {item['subtitle']}"

    source = item["source"]
    place = source["journal"] or source["conference"] or source["publisher"] or ""

    numbers = ""
    if source["volume"]:
        numbers += source["volume"]
    if source["issue"]:
        numbers += f"({source['issue']})"

    parts = [title]
    if place:
        parts.append(place)
    elif item["source_fallback"]:
        parts.append(item["source_fallback"])
    if numbers:
        parts.append(numbers)
    if source["pages"]:
        parts.append(f"pp.{source['pages']}")

    return f"{head}{'，'.join(parts)}．"

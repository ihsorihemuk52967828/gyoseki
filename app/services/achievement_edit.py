# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""業績の追加・編集・削除（段階1）。

方針:
  - 入力は検証してから保存する。日付は補完しない（原表記 date_display が正本）。
  - 削除は論理削除（deleted_at）。復元できる。
  - すべての変更を audit_logs に、変更前後の内容つきで記録する。
  - 同時に更新された場合は上書きしない（updated_at を版の印として照合する）。
"""
import json
import re
from datetime import datetime

from app.extensions import db
from app.models import (
    Achievement,
    AchievementAuthor,
    AchievementCategory,
    AchievementCategoryLink,
    AchievementDetail,
    AuditLog,
    Person,
)
from app.services.publications import normalize_type, type_catalog

# 列の最大長（models と同じ値）
LIMITS = {
    "title": 500, "subtitle": 500, "title_en": 500, "date_display": 100,
    "publication_status": 50, "publisher": 300, "journal_name": 300,
    "conference_name": 300, "volume": 50, "issue": 50, "pages": 100,
    "isbn": 30, "doi": 255, "url": 1000, "language": 50,
}
LABELS = {
    "achievement_type": "種別", "title": "題名", "subtitle": "副題", "title_en": "英題",
    "date_display": "日付（原表記）", "publication_status": "掲載状況", "abstract": "要旨",
    "peer_reviewed": "査読", "is_public": "公開", "display_order": "表示順",
    "publisher": "出版社", "journal_name": "掲載誌", "conference_name": "学会・会議名",
    "volume": "巻", "issue": "号", "pages": "頁", "isbn": "ISBN", "doi": "DOI",
    "url": "URL", "language": "言語", "remarks": "原記載・メモ",
}
CORE_TEXT = ["title", "subtitle", "title_en", "date_display", "publication_status", "abstract"]
DETAIL_TEXT = ["publisher", "journal_name", "conference_name", "volume", "issue",
               "pages", "isbn", "doi", "url", "language", "remarks"]

MAX_AUTHORS = 50
DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
ISBN_RE = re.compile(r"^[0-9Xx\- ]+$")


def now():
    return datetime.now()


def _clean(value):
    """前後の空白を除き、改行をLFにそろえる（ブラウザはテキストエリアをCRLFで送る）。"""
    return (value or "").replace("\r\n", "\n").replace("\r", "\n").strip()


def squash(name):
    """空白（全角を含む）を除いた表記。「山田 太郎」と「山田太郎」を同一視する。"""
    return "".join(str(name).split())


# ---------------------------------------------------------------- 画面用の値

def blank_form(default_type=None):
    values = {name: "" for name in CORE_TEXT + DETAIL_TEXT}
    values.update({
        "achievement_type": default_type or "",
        "peer_reviewed": "", "is_public": False, "display_order": "",
    })
    return {"fields": values, "authors": [], "version": "", "errors": {}, "messages": []}


def form_from_achievement(achievement):
    form = blank_form(normalize_type(achievement.achievement_type))
    values = form["fields"]
    for name in CORE_TEXT:
        values[name] = getattr(achievement, name) or ""
    detail = achievement.detail
    for name in DETAIL_TEXT:
        values[name] = (getattr(detail, name) or "") if detail else ""
    values["peer_reviewed"] = "" if achievement.peer_reviewed is None else str(int(achievement.peer_reviewed))
    values["is_public"] = bool(achievement.is_public)
    values["display_order"] = str(achievement.display_order or 0)

    for index, author in enumerate(achievement.authors, start=1):
        name = author.author_name_display or (author.person.name_ja if author.person else "")
        form["authors"].append({
            "person_id": str(author.person_id), "name": name,
            "contribution": author.contribution or "", "order": str(index), "delete": False,
        })
    form["version"] = version_of(achievement)
    return form


def version_of(achievement):
    return achievement.updated_at.isoformat() if achievement.updated_at else ""


# ---------------------------------------------------------------- 入力の検証

def parse_form(form):
    """request.form を検証する。(整形済みの値, 画面用の form 辞書, エラー一覧) を返す。"""
    catalog = type_catalog()
    codes = {code for code, _ in catalog}
    errors = {}
    values = {}

    def text(name):
        return _clean(form.get(name))

    # 種別
    code = normalize_type(text("achievement_type") or None)
    if code not in codes:
        errors["achievement_type"] = "種別を選んでください。"
    values["achievement_type"] = code or ""

    # 文字列の項目（最大長）
    for name in CORE_TEXT + DETAIL_TEXT:
        value = text(name)
        limit = LIMITS.get(name)
        if limit and len(value) > limit:
            errors[name] = f"{LABELS[name]}は{limit}文字以内にしてください。"
        values[name] = value
    if not values["title"]:
        errors["title"] = "題名は必須です。"

    # 査読（未設定 / あり / なし）
    peer = text("peer_reviewed")
    if peer not in ("", "0", "1"):
        errors["peer_reviewed"] = "査読の値が正しくありません。"
    values["peer_reviewed"] = peer

    values["is_public"] = form.get("is_public") == "1"

    order = text("display_order")          # 空欄＝自動（追加時は同じ種別の最後の番号＋1、編集時は変更しない）
    if order:
        try:
            if not 0 <= int(order) <= 1_000_000:
                raise ValueError
        except ValueError:
            errors["display_order"] = "表示順は0以上の整数にしてください。"
    values["display_order"] = order

    # DOI・URL・ISBN の形式
    doi = values["doi"]
    if doi:
        doi = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", doi, flags=re.I)
        if not DOI_RE.match(doi):
            errors["doi"] = "DOIは「10.xxxx/…」の形式で入力してください。"
        values["doi"] = doi
    if values["url"] and not re.match(r"^https?://\S+$", values["url"]):
        errors["url"] = "URLは http:// または https:// で始めてください。"
    if values["isbn"] and not ISBN_RE.match(values["isbn"]):
        errors["isbn"] = "ISBNは数字・X・ハイフンで入力してください。"

    # 著者
    authors, author_errors = _parse_authors(form)
    errors.update(author_errors)

    screen = {
        "fields": {**values, "is_public": values["is_public"]},
        "authors": authors, "version": text("version"), "errors": errors, "messages": [],
    }
    return values, screen, errors


def _parse_authors(form):
    errors = {}
    try:
        count = max(0, min(int(form.get("a_count", "0")), MAX_AUTHORS))
    except ValueError:
        count = 0

    rows = []
    for index in range(count):
        name = _clean(form.get(f"a{index}_name"))
        person_id = _clean(form.get(f"a{index}_person"))
        contribution = _clean(form.get(f"a{index}_contrib"))
        order_text = _clean(form.get(f"a{index}_order"))
        delete = form.get(f"a{index}_delete") == "1"

        row = {"person_id": person_id, "name": name, "contribution": contribution,
               "order": order_text or str(index + 1), "delete": delete}
        rows.append(row)

    # 検証は、削除指定でも空欄でもない行だけ
    active = []
    for index, row in enumerate(rows):
        if row["delete"] or (not row["name"] and not row["person_id"]):
            continue
        if not row["name"]:
            errors[f"a{index}"] = f"{index + 1}行目：著者名が空です（削除する場合は「削除」にチェックしてください）。"
            continue
        if len(row["name"]) > 300:
            errors[f"a{index}"] = f"{index + 1}行目：著者名は300文字以内にしてください。"
            continue
        try:
            row["_order"] = int(row["order"])
        except ValueError:
            errors[f"a{index}"] = f"{index + 1}行目：順序は整数にしてください。"
            continue
        row["_index"] = index
        active.append(row)

    # 既存の人物IDは実在を確認する（画面の値が書き換えられていても、500にしない）
    for row in active:
        if row["person_id"]:
            if not row["person_id"].isdigit() or db.session.get(Person, int(row["person_id"])) is None:
                errors[f"a{row['_index']}"] = f"{row['_index'] + 1}行目：人物が見つかりません。画面を開き直してください。"

    # 同じ人物が2回入っていないか（人物IDが同じ、または新規行が既存の人物と同じ表記）
    seen = set()
    for row in active:
        if row["person_id"].isdigit():
            key = int(row["person_id"])
        else:
            existing = find_person(row["name"])
            key = existing.person_id if existing else squash(row["name"])
        if key in seen:
            errors[f"a{row['_index']}"] = f"{row['_index'] + 1}行目：同じ人物が重複しています。"
        seen.add(key)

    return rows, errors


def find_person(name):
    target = squash(name)
    for person in db.session.execute(db.select(Person).order_by(Person.person_id)).scalars():
        if squash(person.name_ja) == target:
            return person
    return None


# ---------------------------------------------------------------- 保存

def snapshot(achievement):
    """監査ログ用に、業績の現在の内容を辞書にする。"""
    detail = achievement.detail
    return {
        "achievement_type": achievement.achievement_type,
        **{name: getattr(achievement, name) for name in CORE_TEXT},
        "peer_reviewed": achievement.peer_reviewed,
        "is_public": achievement.is_public,
        "display_order": achievement.display_order,
        "deleted_at": achievement.deleted_at.isoformat() if achievement.deleted_at else None,
        "detail": {name: getattr(detail, name) for name in DETAIL_TEXT} if detail else None,
        "authors": [
            {"person_id": a.person_id, "name": a.author_name_display, "order": a.author_order,
             "contribution": a.contribution, "contribution_status": a.contribution_status}
            for a in achievement.authors
        ],
    }


def write_audit(user, action, record_id, old, new):
    db.session.add(AuditLog(
        user_id=getattr(user, "user_id", None), action=action, table_name="achievements",
        record_id=record_id,
        old_values=json.dumps(old, ensure_ascii=False, default=str) if old is not None else None,
        new_values=json.dumps(new, ensure_ascii=False, default=str) if new is not None else None,
        created_at=now(),
    ))


def save(achievement, values, screen_authors, researcher, user):
    """検証済みの値を保存する。新規なら achievement=None を渡す。保存した業績を返す。"""
    created = achievement is None
    old = None if created else snapshot(achievement)
    stamp = now()

    if created:
        achievement = Achievement(
            researcher_id=researcher.researcher_id, achievement_type=values["achievement_type"],
            title=values["title"], is_public=0, display_order=0, created_at=stamp, updated_at=stamp,
        )
        db.session.add(achievement)
        db.session.flush()

    achievement.achievement_type = values["achievement_type"]
    for name in CORE_TEXT:
        setattr(achievement, name, values[name] or None)
    achievement.title = values["title"]
    achievement.peer_reviewed = None if values["peer_reviewed"] == "" else int(values["peer_reviewed"])
    achievement.is_public = 1 if values["is_public"] else 0
    if values["display_order"] != "":
        achievement.display_order = int(values["display_order"])
    elif created:
        achievement.display_order = _next_display_order(
            values["achievement_type"], achievement.achievement_id, achievement.researcher_id)
    achievement.updated_at = stamp

    detail = achievement.detail
    if detail is None:
        detail = AchievementDetail(achievement_id=achievement.achievement_id)
        db.session.add(detail)
        achievement.detail = detail
    for name in DETAIL_TEXT:
        setattr(detail, name, values[name] or None)

    _replace_authors(achievement, screen_authors, stamp)
    _sync_category_link(achievement)

    db.session.flush()
    write_audit(user, "create" if created else "update", achievement.achievement_id,
                old, snapshot(achievement))
    db.session.commit()
    return achievement


def _next_display_order(type_code, own_id, researcher_id):
    """同じ研究者・同じ種別の、削除されていない業績の最後の番号＋1。教員業績調書は、この登録順で出力する。"""
    last = db.session.execute(
        db.select(db.func.max(Achievement.display_order)).where(
            Achievement.researcher_id == researcher_id,
            Achievement.achievement_type == type_code,
            Achievement.deleted_at.is_(None),
            Achievement.achievement_id != own_id,
        )
    ).scalar()
    return (last or 0) + 1


def _replace_authors(achievement, rows, stamp):
    active = [r for r in rows if not r["delete"] and (r["name"] or r["person_id"]) and r["name"]]
    active.sort(key=lambda r: (int(r["order"]), rows.index(r)))

    # 担当部分の状態（contribution_status）は、同じ人物なら引き継ぐ
    old_status = {a.person_id: a.contribution_status for a in achievement.authors}

    # 順序の一意制約があるため、先に全件を削除して反映してから作り直す
    for author in list(achievement.authors):
        db.session.delete(author)
    db.session.flush()
    db.session.expire(achievement, ["authors"])

    for order, row in enumerate(active, start=1):
        if row["person_id"]:
            person_id = int(row["person_id"])
        else:
            person = find_person(row["name"])
            if person is None:
                person = Person(name_ja=row["name"], created_at=stamp, updated_at=stamp)
                db.session.add(person)
                db.session.flush()
            person_id = person.person_id
        db.session.add(AchievementAuthor(
            achievement_id=achievement.achievement_id, person_id=person_id,
            author_name_display=row["name"], author_order=order,
            contribution=row["contribution"] or None,
            contribution_status=old_status.get(person_id),
        ))
    db.session.flush()
    db.session.expire(achievement, ["authors"])
    achievement.is_single_authored = 1 if len(active) == 1 else 0


def _sync_category_link(achievement):
    """種別コードに対応する分類リンクを1件に揃える。"""
    category = db.session.execute(
        db.select(AchievementCategory).where(
            AchievementCategory.category_code == normalize_type(achievement.achievement_type)
        )
    ).scalar_one_or_none()
    if category is None:
        return
    for link in list(achievement.category_links):
        if link.category_id != category.category_id:
            db.session.delete(link)
    if not any(l.category_id == category.category_id for l in achievement.category_links):
        db.session.add(AchievementCategoryLink(
            achievement_id=achievement.achievement_id, category_id=category.category_id))
    db.session.flush()
    db.session.expire(achievement, ["category_links"])


def set_public(achievement, public, user):
    old = snapshot(achievement)
    achievement.is_public = 1 if public else 0
    achievement.updated_at = now()
    write_audit(user, "publish" if public else "unpublish", achievement.achievement_id,
                {"is_public": old["is_public"]}, {"is_public": achievement.is_public})
    db.session.commit()


def soft_delete(achievement, user):
    stamp = now()
    achievement.deleted_at = stamp
    achievement.updated_at = stamp
    write_audit(user, "delete", achievement.achievement_id, {"deleted_at": None},
                {"deleted_at": stamp.isoformat()})
    db.session.commit()


def restore(achievement, user):
    old = achievement.deleted_at.isoformat() if achievement.deleted_at else None
    achievement.deleted_at = None
    achievement.updated_at = now()
    write_audit(user, "restore", achievement.achievement_id, {"deleted_at": old}, {"deleted_at": None})
    db.session.commit()


def history(achievement_id, limit=20):
    return db.session.execute(
        db.select(AuditLog)
        .where(AuditLog.table_name == "achievements", AuditLog.record_id == achievement_id)
        .order_by(AuditLog.created_at.desc(), AuditLog.log_id.desc())
        .limit(limit)
    ).scalars().all()

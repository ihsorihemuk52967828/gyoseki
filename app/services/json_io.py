# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""Gyoseki 独自 JSON 形式での書き出し・読み出し（v0.3.0 第0段階）。

方針:
  - 1つの JSON ファイルに、業績と記録系8種類を構造化して格納する。
    日付は Date（ISO）と原表記の両方、金額・真偽・表示順も型のまま保持し、
    CSV と違って欠落のない往復を可能にする。
  - 検証と保存は、CSV と同じ処理（achievement_edit / records の parse_form・save）
    を使う。取り込みはプレビュー（parse）→確定（commit）の2段階で、
    重複は既定で飛ばす。
  - バックアップ（zip）は DB の保全用、本形式は交換用と役割を分ける。
"""
import json
from datetime import datetime

from sqlalchemy.orm import joinedload, selectinload
from werkzeug.datastructures import MultiDict

from app.extensions import db
from app.models import Achievement
from app.services import achievement_edit as edit
from app.services import csv_io
from app.services import csv_records as rcsv
from app.services import records as rec

FORMAT_VERSION = 1

ACH_FIELDS = ("achievement_type", "title", "subtitle", "title_en",
              "date_display", "publication_status", "abstract")
DETAIL_FIELDS = ("publisher", "journal_name", "conference_name", "volume",
                 "issue", "pages", "isbn", "doi", "url", "language", "remarks")


# ---------------------------------------------------------------- 書き出し

def export_data(researcher):
    """現在のデータを、交換用 JSON の辞書にする。"""
    achievements = db.session.execute(
        db.select(Achievement)
        .options(joinedload(Achievement.detail), selectinload(Achievement.authors))
        .where(Achievement.researcher_id == researcher.researcher_id,
               Achievement.deleted_at.is_(None))
    ).unique().scalars().all()
    achievements.sort(key=lambda a: (a.display_order or 0, a.achievement_id))

    records = {}
    for slug, spec in rec.SPECS.items():
        rows = db.session.execute(
            db.select(spec.model).where(
                spec.model.researcher_id == researcher.researcher_id,
                spec.model.deleted_at.is_(None))
        ).scalars().all()
        rows.sort(key=spec.sort_key)
        records[slug] = [_export_record(spec, row) for row in rows]

    return {
        "app": "gyoseki",
        "format_version": FORMAT_VERSION,
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "researcher": {"name": researcher.name_ja},
        "achievements": [_export_achievement(a) for a in achievements],
        "records": records,
    }


def export_json(researcher):
    return json.dumps(export_data(researcher), ensure_ascii=False, indent=2)


def _export_achievement(a):
    detail = a.detail
    item = {f: getattr(a, f) for f in ACH_FIELDS}
    item["peer_reviewed"] = None if a.peer_reviewed is None else bool(a.peer_reviewed)
    item["is_public"] = bool(a.is_public)
    item["display_order"] = a.display_order
    item["detail"] = {f: (getattr(detail, f) if detail else None) for f in DETAIL_FIELDS}
    authors = sorted(a.authors, key=lambda x: (x.author_order or 0, x.person_id or 0))
    item["authors"] = [{"name": x.author_name_display, "contribution": x.contribution}
                       for x in authors]
    return item


def _export_record(spec, record):
    item = {}
    cat_names = None
    for f in spec.fields:
        v = getattr(record, f.name)
        if v is None:
            item[f.name] = None
        elif f.kind == "date":
            item[f.name] = v.isoformat()
        elif f.kind == "decimal":
            item[f.name] = str(v)
        elif f.kind == "select":
            if cat_names is None:
                cat_names = rcsv._category_names(spec)
            item["category"] = _category_code(spec, v)
        else:
            item[f.name] = v
    for m in spec.multis:
        item[m.name] = [link.category.category_code for link in
                        sorted(record.category_links, key=lambda l: l.category.display_order)]
    for cs in spec.children:
        item[cs.name] = [{"name": getattr(r, cs.name_field), "role": getattr(r, cs.role_field)}
                        for r in rec.child_rows(cs, record, spec)]
    item["is_public"] = bool(record.is_public)
    item["display_order"] = record.display_order
    return item


def _category_code(spec, category_id):
    model = None
    from app.models import EducationActivityCategory, SocialActivityCategory
    model = SocialActivityCategory if spec.slug == "social" else EducationActivityCategory
    row = db.session.get(model, category_id)
    return row.category_code if row else None


# ---------------------------------------------------------------- 取り込み

def _text(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return ""
    return str(value)


def _parse_achievement(item, researcher, index):
    row = {"kind": "業績", "section": "achievements", "index": index,
           "title": _text(item.get("title")), "errors": [], "warnings": [],
           "duplicate": None}
    if not isinstance(item, dict):
        row["errors"].append("業績の項目がオブジェクトではありません。")
        return row
    form = {}
    for f in ACH_FIELDS:
        form[f] = _text(item.get(f))
    detail = item.get("detail") or {}
    for f in DETAIL_FIELDS:
        form[f] = _text(detail.get(f))
    peer = item.get("peer_reviewed")
    if peer is None:
        form["peer_reviewed"] = ""
    elif isinstance(peer, bool):
        form["peer_reviewed"] = "1" if peer else "0"
    else:
        row["errors"].append("peer_reviewed は true / false / null で書いてください。")
        form["peer_reviewed"] = ""
    if item.get("is_public"):
        form["is_public"] = "1"
    form["display_order"] = _text(item.get("display_order"))
    authors = item.get("authors") or []
    form["a_count"] = str(len(authors))
    for i, author in enumerate(authors):
        author = author if isinstance(author, dict) else {}
        form[f"a{i}_name"] = _text(author.get("name"))
        form[f"a{i}_person"] = ""
        form[f"a{i}_contrib"] = _text(author.get("contribution"))
        form[f"a{i}_order"] = str(i + 1)
    values, screen, errors = edit.parse_form(form)
    for msg in errors.values():
        if msg not in row["errors"]:
            row["errors"].append(msg)
    row["values"] = values
    row["screen_authors"] = screen["authors"]
    if not row["errors"]:
        row["dup_key"] = (values["achievement_type"], values["title"],
                          values["date_display"] or "")
    return row


def _parse_record(spec, item, index, cat_map):
    row = {"kind": spec.title, "section": spec.slug, "index": index,
           "title": "", "errors": [], "warnings": [], "duplicate": None}
    if not isinstance(item, dict):
        row["errors"].append("項目がオブジェクトではありません。")
        return row
    title_field = rcsv.TITLE_FIELDS[spec.slug]
    row["title"] = _text(item.get(title_field))

    form = MultiDict()
    for f in spec.fields:
        if f.kind == "select" and spec.slug == "social":
            raw = _text(item.get("category"))
            if raw:
                cid = cat_map.get(raw)
                if cid is None:
                    row["errors"].append(f"分類『{raw}』が見つかりません。")
                    raw = ""
                else:
                    raw = str(cid)
            form[f.name] = raw
        else:
            form[f.name] = _text(item.get(f.name))
    if item.get("is_public"):
        form["is_public"] = "1"
    form["display_order"] = _text(item.get("display_order"))
    for m in spec.multis:
        for part in item.get(m.name) or []:
            cid = cat_map.get(_text(part))
            if cid is None:
                row["errors"].append(f"分類『{part}』が見つかりません。")
            else:
                form.add(m.name, str(cid))
    for cs in spec.children:
        members = item.get(cs.name) or []
        form[f"{cs.name}_count"] = str(len(members))
        for i, member in enumerate(members):
            member = member if isinstance(member, dict) else {}
            form[f"{cs.name}_{i}_name"] = _text(member.get("name"))
            form[f"{cs.name}_{i}_role"] = _text(member.get("role"))
            form[f"{cs.name}_{i}_order"] = str(i + 1)
            form[f"{cs.name}_{i}_person"] = ""
            form[f"{cs.name}_{i}_id"] = ""
    values, _screen, errors = rec.parse_form(spec, form)
    for msg in errors.values():
        if msg not in row["errors"]:
            row["errors"].append(msg)
    row["values"] = values
    if not row["errors"]:
        row["warnings"].extend(rec.check_dates(spec, values))
        row["dup_key"] = rcsv.DUP_KEYS[spec.slug](values)
    return row


def parse(text, researcher):
    """JSON文字列を検証し、プレビュー用の報告を返す。DBには書かない。"""
    report = {"fatal": None, "rows": [], "warnings": [],
              "summary": {"total": 0, "ok": 0, "duplicates": 0, "errors": 0}}
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        report["fatal"] = "JSONとして読み取れませんでした。"
        return report
    if not isinstance(data, dict):
        report["fatal"] = "ファイルの形式が違います（最上位はオブジェクトにしてください）。"
        return report
    if data.get("app") not in (None, "gyoseki"):
        report["fatal"] = "Gyoseki の JSON ファイルではありません。"
        return report
    version = data.get("format_version")
    if version is not None and version != FORMAT_VERSION:
        report["fatal"] = f"未対応の形式版です（format_version: {version}）。"
        return report

    rows = []
    ach_items = data.get("achievements") or []
    if not isinstance(ach_items, list):
        report["fatal"] = "achievements は配列にしてください。"
        return report
    existing_ach = csv_io._existing_keys(researcher)
    seen_ach = set()
    for i, item in enumerate(ach_items, start=1):
        row = _parse_achievement(item, researcher, i)
        key = row.get("dup_key")
        if key:
            if key in existing_ach:
                row["duplicate"] = "db"
            elif key in seen_ach:
                row["duplicate"] = "file"
            else:
                seen_ach.add(key)
        rows.append(row)

    records_data = data.get("records") or {}
    if not isinstance(records_data, dict):
        report["fatal"] = "records はオブジェクトにしてください。"
        return report
    for slug, items in records_data.items():
        spec = rec.get_spec(slug)
        if spec is None:
            report["warnings"].append(f"知らない種類の記録は飛ばします：{slug}")
            continue
        if not isinstance(items, list):
            report["warnings"].append(f"{spec.title}の記録が配列ではないため、飛ばします。")
            continue
        cat_map = rcsv._category_map(spec)
        existing = rcsv._existing_keys(spec, researcher)
        seen = set()
        for i, item in enumerate(items, start=1):
            row = _parse_record(spec, item, i, cat_map)
            key = row.get("dup_key")
            if key:
                if key in existing:
                    row["duplicate"] = "db"
                elif key in seen:
                    row["duplicate"] = "file"
                else:
                    seen.add(key)
            rows.append(row)

    report["rows"] = rows
    summary = report["summary"]
    summary["total"] = len(rows)
    summary["errors"] = sum(1 for r in rows if r["errors"])
    summary["duplicates"] = sum(1 for r in rows if not r["errors"] and r["duplicate"])
    summary["ok"] = summary["total"] - summary["errors"] - summary["duplicates"]
    return report


def commit(report, researcher, user, include_duplicates=False):
    """プレビュー済みの報告を取り込む。エラー行は常に飛ばす。"""
    result = {"imported": 0, "skipped_duplicates": 0, "skipped_errors": 0}
    for row in report["rows"]:
        if row["errors"]:
            result["skipped_errors"] += 1
            continue
        if row["duplicate"] and not include_duplicates:
            result["skipped_duplicates"] += 1
            continue
        if row["section"] == "achievements":
            edit.save(None, row["values"], row["screen_authors"], researcher, user)
        else:
            spec = rec.get_spec(row["section"])
            rec.save(spec, None, row["values"], researcher, user)
        result["imported"] += 1
    return result

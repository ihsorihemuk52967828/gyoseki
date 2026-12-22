# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""記録系（経歴・学歴など8種類）のCSV入出力（第2段階）。

方針:
  - 列は、画面側の項目定義（records.SPECS）から導く。画面の項目が変われば追随する。
  - 検証と保存は、画面と同じ records.parse_form / save を使う。
  - 日付は YYYY-MM-DD を標準とし、YYYY-MM（年月のみ）は種類ごとの規則で日を補う
    （開始・取得・入会は1日、終了・退会は月末日、学歴は区分で決める）。
    原表記はそのまま保存し、原表記だけから日付を推定することはしない。
  - 取り込みはプレビュー（parse）→確定（commit）の2段階。重複は既定で飛ばす。
"""
import calendar
import csv
import io
import re
from datetime import date

from werkzeug.datastructures import MultiDict

from app.extensions import db
from app.models import EducationActivityCategory, SocialActivityCategory
from app.services import records as rec
from app.services.csv_io import _bool_cell

# プレビューで代表として出す項目
TITLE_FIELDS = {
    "career": "institution", "education": "institution",
    "qualifications": "qualification_name", "societies": "organization_name",
    "teaching": "course_name", "social": "title",
    "education_activity": "title", "grants": "research_title",
}


def _key(*vals):
    return tuple(
        "" if v is None else (v.isoformat() if hasattr(v, "isoformat") else v)
        for v in vals)


# 重複の判定（設計案 第2段階 4章）
DUP_KEYS = {
    "career": lambda v: _key(v["institution"], v["department"], v["position"],
                             v["start_date_display"] or v["start_date"]),
    "education": lambda v: _key(v["institution"], v["event_type"],
                                v["event_date_display"] or v["event_date"]),
    "qualifications": lambda v: _key(v["qualification_name"],
                                     v["date_display"] or v["acquired_date"]),
    "societies": lambda v: _key(v["organization_name"], v["membership_type"], v["start_date"]),
    "teaching": lambda v: _key(v["institution"], v["course_name"], v["start_date"]),
    "social": lambda v: _key(v["category_id"], v["title"],
                             v["date_display"] or v["start_date"]),
    "education_activity": lambda v: _key(v["title"], v["date_display"]),
    "grants": lambda v: _key(v["grant_type"], v["research_title"],
                             v["date_display"] or v["start_date"]),
}


# ---------------------------------------------------------------- 列の定義

def columns_for(spec):
    """[(見出し, 種別, キー)]。種別は field / multi / children / public / order。"""
    cols = []
    for m in spec.multis:
        cols.append(("分類", "multi", m.name))
    for f in spec.fields:
        cols.append((f.label, "field", f.name))
    for cs in spec.children:
        cols.append((cs.label, "children", cs.name))
    cols.append(("公開", "public", "is_public"))
    cols.append(("表示順", "order", "display_order"))
    return cols


def headers_for(spec):
    return [h for h, _kind, _key in columns_for(spec)]


def _required_headers(spec):
    req = [f.label for f in spec.fields if f.required]
    for m in spec.multis:
        if m.required:
            req.append("分類")
    return req


# ---------------------------------------------------------------- 分類の解決

def _category_map(spec):
    """分類の表記（名前・コード）→ category_id。分類を持つ種類だけが使う。"""
    if spec.slug == "social":
        rows = db.session.execute(db.select(SocialActivityCategory)).scalars().all()
    elif spec.slug == "education_activity":
        rows = db.session.execute(db.select(EducationActivityCategory)).scalars().all()
    else:
        return {}
    mapping = {}
    for c in rows:
        mapping[c.category_name] = c.category_id
        mapping[c.category_code] = c.category_id
    return mapping


def _category_names(spec):
    """category_id → 分類名（書き出し用）。"""
    if spec.slug == "social":
        rows = db.session.execute(db.select(SocialActivityCategory)).scalars().all()
    elif spec.slug == "education_activity":
        rows = db.session.execute(db.select(EducationActivityCategory)).scalars().all()
    else:
        return {}
    return {c.category_id: c.category_name for c in rows}


# ---------------------------------------------------------------- 日付の補完

def _complete_date(spec, field_name, raw, raw_values):
    """YYYY-MM（年月のみ）に、種類ごとの規則で日を補う。それ以外はそのまま返す。"""
    v = (raw or "").strip()
    if not re.fullmatch(r"\d{4}-\d{2}", v):
        return v
    year, month = (int(p) for p in v.split("-"))
    if not 1 <= month <= 12:
        return v
    rule = next((r for r in spec.date_rules if r.date_field == field_name), None)
    edge = None
    if rule is not None:
        edge = rule.edge(raw_values) if callable(rule.edge) else rule.edge
    day = calendar.monthrange(year, month)[1] if edge == "end" else 1
    return date(year, month, day).isoformat()


# ---------------------------------------------------------------- 子の行

_MEMBER_RE = re.compile(r"^(.+?)[（(](.+)[）)]$")


def _parse_members(text):
    """「氏名（役割）; 氏名」の記法を [(氏名, 役割または None), ...] にする。"""
    v = (text or "").strip()
    if not v:
        return []
    members = []
    for part in re.split(r"[;；]", v):
        part = part.strip()
        if not part:
            continue
        m = _MEMBER_RE.match(part)
        if m:
            members.append((m.group(1).strip(), m.group(2).strip() or None))
        else:
            members.append((part, None))
    return members


def _format_members(rows):
    return "; ".join(
        f"{name}（{role}）" if role else name for name, role in rows)


# ---------------------------------------------------------------- 取り込み

def _parse_row(spec, cell, researcher, line_no, cat_map):
    cols = columns_for(spec)
    title_field = TITLE_FIELDS[spec.slug]
    title_label = next(f.label for f in spec.fields if f.name == title_field)
    row = {"line_no": line_no, "title": (cell.get(title_label) or "").strip(),
           "errors": [], "warnings": [], "duplicate": None}

    raw_values = {}
    for f in spec.fields:
        raw_values[f.name] = (cell.get(f.label) or "").strip()

    form = MultiDict()
    # select（社会貢献の分類）は、名前・コードをIDに解決してから入れる
    for f in spec.fields:
        raw = raw_values[f.name]
        if f.kind == "date":
            raw = _complete_date(spec, f.name, raw, raw_values)
        if f.kind == "select" and spec.slug == "social":
            if raw:
                cid = cat_map.get(raw)
                if cid is None:
                    row["errors"].append(f"分類『{raw}』が見つかりません（分類名か、コード（S01など）で書いてください）。")
                    raw = ""
                else:
                    raw = str(cid)
        form[f.name] = raw

    public = _bool_cell(cell.get("公開"))
    if public == "invalid":
        row["errors"].append("公開の値が解釈できません（公開・非公開、または有・無で書いてください）。")
        public = None
    if public:
        form["is_public"] = "1"
    form["display_order"] = (cell.get("表示順") or "").strip()

    for m in spec.multis:
        picked = []
        for part in re.split(r"[;；]", cell.get("分類") or ""):
            part = part.strip()
            if not part:
                continue
            cid = cat_map.get(part)
            if cid is None:
                row["errors"].append(f"分類『{part}』が見つかりません（分類名か、コード（E01など）で書いてください）。")
            else:
                picked.append(str(cid))
        for cid in picked:
            form.add(m.name, cid)

    for cs in spec.children:
        members = _parse_members(cell.get(cs.label))
        form[f"{cs.name}_count"] = str(len(members))
        for i, (name, role) in enumerate(members):
            form[f"{cs.name}_{i}_name"] = name
            form[f"{cs.name}_{i}_role"] = role or ""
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
        row["dup_key"] = DUP_KEYS[spec.slug](values)
    return row


def _existing_keys(spec, researcher):
    model = spec.model
    rows = db.session.execute(
        db.select(model).where(model.researcher_id == researcher.researcher_id,
                               model.deleted_at.is_(None))
    ).scalars().all()
    keys = set()
    for record in rows:
        values = {f.name: getattr(record, f.name) for f in spec.fields}
        keys.add(DUP_KEYS[spec.slug](values))
    return keys


def parse(spec, text, researcher):
    """CSV文字列を検証し、プレビュー用の報告を返す。DBには書かない。"""
    report = {"fatal": None, "rows": [], "warnings": [],
              "summary": {"total": 0, "ok": 0, "duplicates": 0, "errors": 0}}
    reader = csv.reader(io.StringIO(text))
    try:
        header = next(reader)
    except StopIteration:
        report["fatal"] = "ファイルが空です。"
        return report
    header = [h.strip() for h in header]
    headers = headers_for(spec)
    missing = [h for h in _required_headers(spec) if h not in header]
    if missing:
        report["fatal"] = "必須の列がありません：" + "、".join(missing)
        return report
    unknown = [h for h in header if h and h not in headers]
    if unknown:
        report["warnings"].append("知らない列は無視します：" + "、".join(unknown))
    index = {h: i for i, h in enumerate(header) if h in headers}

    cat_map = _category_map(spec)
    existing = _existing_keys(spec, researcher)
    seen = {}
    for line_no, raw in enumerate(reader, start=2):
        if not raw or all(not c.strip() for c in raw):
            continue
        cell = {h: (raw[i] if i < len(raw) else "") for h, i in index.items()}
        row = _parse_row(spec, cell, researcher, line_no, cat_map)
        key = row.get("dup_key")
        if key:
            if key in existing:
                row["duplicate"] = "db"
            elif key in seen:
                row["duplicate"] = "file"
            else:
                seen[key] = line_no
        report["rows"].append(row)

    summary = report["summary"]
    summary["total"] = len(report["rows"])
    summary["errors"] = sum(1 for r in report["rows"] if r["errors"])
    summary["duplicates"] = sum(1 for r in report["rows"] if not r["errors"] and r["duplicate"])
    summary["ok"] = summary["total"] - summary["errors"] - summary["duplicates"]
    return report


def commit(report, spec, researcher, user, include_duplicates=False):
    """プレビュー済みの報告を取り込む。エラー行は常に飛ばす。"""
    result = {"imported": 0, "skipped_duplicates": 0, "skipped_errors": 0}
    for row in report["rows"]:
        if row["errors"]:
            result["skipped_errors"] += 1
            continue
        if row["duplicate"] and not include_duplicates:
            result["skipped_duplicates"] += 1
            continue
        rec.save(spec, None, row["values"], researcher, user)
        result["imported"] += 1
    return result


# ---------------------------------------------------------------- 書き出し

def export_csv(spec, researcher):
    """現在の記録を、取り込みと同じ形式のCSV文字列にする。"""
    model = spec.model
    rows = db.session.execute(
        db.select(model).where(model.researcher_id == researcher.researcher_id,
                               model.deleted_at.is_(None))
    ).scalars().all()
    rows.sort(key=spec.sort_key)
    cat_names = _category_names(spec)

    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(headers_for(spec))
    for record in rows:
        writer.writerow(_export_row(spec, record, cat_names))
    return buf.getvalue()


def _export_row(spec, record, cat_names):
    values = {}
    for f in spec.fields:
        v = getattr(record, f.name)
        if v is None:
            values[f.label] = ""
        elif f.kind == "date":
            values[f.label] = v.isoformat()
        elif f.kind == "decimal":
            values[f.label] = rec._decimal_text(v)
        elif f.kind == "select":
            values[f.label] = cat_names.get(v, str(v))
        else:
            values[f.label] = str(v)
    for m in spec.multis:
        codes = [link.category.category_code for link in
                 sorted(record.category_links, key=lambda l: l.category.display_order)]
        values["分類"] = "; ".join(codes)
    for cs in spec.children:
        members = [(getattr(r, cs.name_field), getattr(r, cs.role_field))
                   for r in rec.child_rows(cs, record, spec)]
        values[cs.label] = _format_members(members)
    values["公開"] = "公開" if record.is_public else "非公開"
    values["表示順"] = str(record.display_order or "")
    return [values.get(h, "") for h in headers_for(spec)]


# ---------------------------------------------------------------- テンプレート

_EXAMPLES = {
    "career": {"機関": "（記入例）○○大学", "部局": "教育学部", "職名": "教授",
               "開始（原表記）": "平成19年4月", "開始日": "2007-04",
               "終了（原表記）": "令和8年3月", "終了日": "2026-03"},
    "education": {"学校": "（記入例）○○大学", "学部": "教育学部", "区分": "卒業",
                  "日付（原表記）": "昭和59年3月", "日付": "1984-03"},
    "qualifications": {"資格・免許の名称": "（記入例）中学校教諭一級普通免許状",
                       "取得（原表記）": "昭和59年3月", "取得日": "1984-03"},
    "societies": {"学会・団体名": "（記入例）○○学会", "区分": "正会員", "入会日": "1990-04"},
    "teaching": {"機関": "（記入例）○○大学", "授業名": "教育心理学",
                 "開始日": "2007-04", "終了日": "2026-03"},
    "social": {"分類": "公的貢献（公的審議会・委員会等）",
               "題名・活動名": "（記入例）○○市教育委員会委員",
               "日付（原表記）": "平成20年5月", "開始日": "2008-05"},
    "education_activity": {"分類": "E01", "題名・活動名": "（記入例）教育方法の実践",
                           "日付（原表記）": "平成12年4月"},
    "grants": {"種類・種目": "科学研究費補助金（基盤研究C）",
               "研究テーマ": "（記入例）○○の研究", "代表者・分担者の別": "代表者",
               "期間（原表記）": "2005–2007年度", "開始日": "2005-04", "終了日": "2008-03",
               "金額": "1200000", "金額の単位": "円", "共同研究者": "佐藤 花子（分担者）"},
}


def template_csv(spec):
    """見出しと記入例1行のCSV文字列を返す。"""
    example = _EXAMPLES.get(spec.slug, {})
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(headers_for(spec))
    writer.writerow([example.get(h, "") for h in headers_for(spec)])
    return buf.getvalue()

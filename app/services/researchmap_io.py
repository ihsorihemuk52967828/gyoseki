# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""researchmap 形式（JSON / JSONL）の業績取り込みと書き出し。

方針:
  - researchmap の実形式は、各項目が insert（アクション名・種別）と
    merge（アクションタイプ・項目）の包みである。取り込みでは包みを解き、
    書き出しでは包みを付ける。包みのない平らな形（@type で種別判定）も
    取り込みでは引き続き受け付ける。
  - 項目ID（insert.id / insert.user_id）は保持しない・付けない。
  - 対象は業績4種（論文、講演・口頭発表等、書籍等出版物、MISC）と記録系。
    対象外の種別（researchers、research_interests、research_areas 等）は、
    プレビューで「未対応」と明示して飛ばす。
  - 検証と保存は CSV / JSON と同じ処理（achievement_edit の parse_form・save）
    を使う。取り込みはプレビュー（parse）→確定（commit）の2段階で、
    重複は既定で飛ばす。
  - 対応できない項目は、無言で捨てずプレビューの注意にまとめて知らせる。
"""
import calendar
import json
import re

from sqlalchemy.orm import joinedload, selectinload

from app.extensions import db
from app.models import Achievement
from app.services import achievement_edit as edit
from app.services import csv_io
from app.services import csv_records as rcsv
from app.services import json_io as jsvc
from app.services import records as rec
from app.services.publications import normalize_type

TYPE_MAP = {
    "published_papers": ("PAPER", "論文"),
    "presentations": ("PRESENTATION", "講演・口頭発表等"),
    "books_etc": ("BOOK", "書籍等出版物"),
    "misc": ("OTHER", "MISC"),
}

TITLE_FIELDS = {
    "published_papers": "paper_title",
    "presentations": "presentation_title",
    "books_etc": "book_title",
    "misc": "paper_title",
    "awards": "award_name",
}

AUTHOR_FIELDS = {
    "published_papers": "authors",
    "presentations": "presenters",
    "books_etc": "authors",
    "misc": "authors",
    "awards": "winners",
}

ROLE_LABELS = {
    "single_author": "単著",
    "joint_author": "共著",
    "editor": "編著",
    "supervisor": "監修",
    "translator": "翻訳",
    "others": "その他",
}

# 取り込めない項目の表示名（ファイル全体でまとめて注意に出す）
UNMAPPED_LABELS = {
    "authorship": "著者区分",
    "is_international_journal": "国内・国際区分",
    "is_international_collaboration": "国際共著",
    "published_paper_type": "出版物の種別コード",
    "presentation_type": "会議種別コード",
    "book_type": "著書種別コード",
    "embargo_date": "公開猶予",
    "major_achievement": "主要な業績の指定",
    "custom_items": "カスタム項目",
    "job_class": "職階",
    "teaching_category": "科目区分",
}
UNMAPPED_KEYS = set(UNMAPPED_LABELS)


# ---------------------------------------------------------------- 汎用

def _text(value):
    if value is None or isinstance(value, (dict, list, bool)):
        return ""
    return str(value)


def _localized(value):
    """{"ja": ..., "en": ...} または文字列から (日本語, 英語) を返す。"""
    if isinstance(value, dict):
        return _text(value.get("ja")), _text(value.get("en"))
    if isinstance(value, str):
        return value, ""
    return "", ""


def _names(value):
    """著者・発表者の構造から、表示名の並びを返す（日本語を優先）。"""
    items = None
    if isinstance(value, dict):
        items = value.get("ja") or value.get("en")
    elif isinstance(value, list):
        items = value
    names = []
    for item in items or []:
        if isinstance(item, dict):
            name = _text(item.get("name"))
        else:
            name = _text(item)
        if name:
            names.append(name)
    return names


def _bool(value):
    if value is True or value == "TRUE":
        return True
    if value is False or value == "FALSE":
        return False
    return None


def _record_type(record):
    raw = record.get("@type") or record.get("type") or ""
    if isinstance(raw, list):
        raw = raw[0] if raw else ""
    raw = str(raw)
    return raw.rsplit("/", 1)[-1].rsplit("#", 1)[-1].rsplit(":", 1)[-1]


def _unwrap(record):
    """insert / merge の包みを解き、merge の項目に種別を付けた辞書を返す。

    insert.id と insert.user_id は保持しない。包みのない項目はそのまま返す。
    """
    if not isinstance(record, dict):
        return record
    insert = record.get("insert")
    merge = record.get("merge")
    if isinstance(insert, dict) and isinstance(merge, dict):
        unwrapped = dict(merge)
        rtype = _text(insert.get("type"))
        if rtype and not unwrapped.get("@type"):
            unwrapped["@type"] = rtype
        return unwrapped
    return record


def _unwrap_all(records):
    return [_unwrap(r) for r in records]


def _identifiers(record):
    """identifiers を {種別: [値, ...]} に正規化する。

    実形式は辞書（{"isbn": [...], "grant_number": [...]}）、旧形式は配列
    （[{"type": "doi", "value": ...}]）。値は文字列・配列の両方に対応する。
    """
    result = {}
    raw = record.get("identifiers")
    if isinstance(raw, dict):
        for itype, values in raw.items():
            if isinstance(values, list):
                vals = [_text(v) for v in values]
            else:
                vals = [_text(values)]
            vals = [v for v in vals if v]
            if vals:
                result[_text(itype)] = vals
    elif isinstance(raw, list):
        for ident in raw:
            if not isinstance(ident, dict):
                continue
            itype, ivalue = _text(ident.get("type")), _text(ident.get("value"))
            if itype and ivalue:
                result.setdefault(itype, []).append(ivalue)
    return result


def _localized_text(value):
    """日英辞書または文字列から、表示用の文字列（日本語優先）を返す。"""
    ja, en = _localized(value)
    return ja or en


def _load_records(text):
    """JSON（配列・オブジェクト・種別ごとの配列）または JSONL を、項目の並びにする。"""
    text = (text or "").strip()
    if not text:
        return None, "ファイルが空です。"
    data = None
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if data is not None:
        if isinstance(data, list):
            return _unwrap_all([r for r in data if isinstance(r, dict)]), None
        if isinstance(data, dict):
            graph = data.get("@graph")
            if isinstance(graph, list):
                return _unwrap_all([r for r in graph if isinstance(r, dict)]), None
            grouped = [item for value in data.values() if isinstance(value, list)
                       for item in value if isinstance(item, dict)]
            if grouped:
                return _unwrap_all(grouped), None
            return _unwrap_all([data]), None
        return None, "ファイルの形式が違います。"
    records = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except ValueError:
            return None, "JSONまたはJSONLとして読み取れませんでした。"
        if isinstance(item, dict):
            records.append(item)
    if not records:
        return None, "取り込める項目がありませんでした。"
    return _unwrap_all(records), None


# ---------------------------------------------------------------- 変換

def _pages(record):
    start = _text(record.get("starting_page"))
    end = _text(record.get("ending_page"))
    if start and end:
        return f"{start}-{end}"
    return start or end


def _convert(record, rtype, researcher, unmapped):
    """researchmap の1項目を、achievement_edit.parse_form 用のフォームにする。"""
    form = {}
    code, _label = TYPE_MAP[rtype]
    if rtype == "misc":
        ptype = _text(record.get("published_paper_type"))
        if ptype in ("research_report", "research_report_reviewed"):
            code = "REPORT"
        elif ptype:
            unmapped.add("published_paper_type")
    form["achievement_type"] = code

    title, title_en = _localized(record.get(TITLE_FIELDS[rtype]))
    form["title"] = title or title_en
    form["title_en"] = title_en if title else ""
    form["subtitle"] = ""
    form["abstract"] = _localized_text(record.get("description"))
    form["publication_status"] = ""

    date = _text(record.get("publication_date"))
    if rtype == "presentations" and not date:
        date = _text(record.get("from_event_date"))
    form["date_display"] = date

    form["publisher"] = _localized(record.get("publisher"))[0]
    form["journal_name"] = _localized(record.get("publication_name"))[0]
    form["conference_name"] = _localized(record.get("event"))[0] if rtype == "presentations" else ""
    form["volume"] = _text(record.get("volume"))
    form["issue"] = _text(record.get("number"))
    form["pages"] = _pages(record)
    form["isbn"] = ""
    form["doi"] = ""
    for itype, values in _identifiers(record).items():
        if itype == "doi":
            form["doi"] = values[0]
        elif itype == "isbn":
            form["isbn"] = values[0]
        else:
            unmapped.add("identifiers")

    urls = []
    for item in record.get("see_also") or []:
        if isinstance(item, str):
            urls.append(item)
        elif isinstance(item, dict):
            url = _text(item.get("@id")) or _text(item.get("url"))
            if url:
                urls.append(url)
    form["url"] = urls[0] if urls else ""
    if len(urls) > 1:
        unmapped.add("see_also")

    languages = record.get("languages") or []
    form["language"] = _text(languages[0]) if languages else ""

    referee = _bool(record.get("referee"))
    form["peer_reviewed"] = "" if referee is None else ("1" if referee else "0")

    if record.get("display") not in ("researchers_only", "closed"):
        form["is_public"] = "1"
    form["display_order"] = ""

    remarks = []
    if rtype == "books_etc":
        # 総ページ数は項目を持たず備考に残す（書き戻しはしない）
        total = _text(record.get("total_page")) or _text(record.get("total_page_count"))
        if total:
            remarks.append(f"総ページ数：{total}")
    if rtype == "presentations":
        start = _text(record.get("from_event_date"))
        end = _text(record.get("to_event_date"))
        if start and (start != date or end):
            remarks.append(f"開催日：{start}" + (f"〜{end}" if end and end != start else ""))
        if _bool(record.get("invited")):
            remarks.append("招待あり")
    form["remarks"] = "／".join(remarks)

    authors = _names(record.get(AUTHOR_FIELDS[rtype]))
    raw_authors = record.get(AUTHOR_FIELDS[rtype])
    ja_authors = raw_authors.get("ja") if isinstance(raw_authors, dict) else None
    if any(isinstance(a, dict) and a.get("authorship") for a in ja_authors or []):
        unmapped.add("authorship")
    role = ROLE_LABELS.get(_text(record.get("book_owner_role"))) if rtype == "books_etc" else None
    form["a_count"] = str(len(authors))
    for i, name in enumerate(authors):
        form[f"a{i}_name"] = name
        form[f"a{i}_person"] = ""
        contrib = ""
        if role and edit.squash(name) == edit.squash(researcher.name_ja):
            contrib = role
        form[f"a{i}_contrib"] = contrib
        form[f"a{i}_order"] = str(i + 1)

    for key in UNMAPPED_KEYS:
        if key in record and record.get(key) not in (None, "", False):
            if not (rtype == "misc" and key == "published_paper_type"):
                unmapped.add(key)
    return form


def _achievement_row(form, label, index):
    row = {"kind": f"業績（{label}）", "section": "achievements", "index": index,
           "title": form["title"], "errors": [], "warnings": [], "duplicate": None}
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


def _parse_record(record, researcher, index, unmapped):
    rtype = _record_type(record)
    if rtype in TYPE_MAP:
        _code, label = TYPE_MAP[rtype]
        form = _convert(record, rtype, researcher, unmapped)
        return _achievement_row(form, label, index)
    if rtype == "awards":
        return _achievement_row(_convert_award(record), "受賞歴", index)
    if rtype in RECORD_CONVERTERS:
        slug, converter = RECORD_CONVERTERS[rtype]
        spec = rec.get_spec(slug)
        item = converter(record, researcher, unmapped)
        row = jsvc._parse_record(spec, item, index, rcsv._category_map(spec))
        row["_spec"] = spec
        return row
    title = ""
    for key, value in record.items():
        if key.endswith("_title") or key in ("title", "award_name"):
            title = _localized(value)[0]
            if title:
                break
    return {"kind": "未対応の種別", "section": "unsupported", "index": index,
            "title": title, "errors": [], "warnings": [],
            "duplicate": None, "unsupported": rtype or "（種別不明）"}


# ---------------------------------------------------------------- 記録系の変換

def _pick(record, *keys):
    for key in keys:
        if record.get(key) not in (None, ""):
            return record.get(key)
    return None


def _date_value(raw, kind):
    """researchmap の日付（yyyy / yyyy-mm / yyyy-mm-dd、9999 は現在）を ISO 日付にする。

    kind は "start"（月初日）または "end"（月末日）。
    """
    s = _text(raw).strip()
    if not s or s == "9999":
        return ""
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m:
        return s
    m = re.fullmatch(r"(\d{4})-(\d{1,2})", s)
    if m:
        year, month = int(m.group(1)), int(m.group(2))
        day = 1 if kind == "start" else calendar.monthrange(year, month)[1]
        return f"{year:04d}-{month:02d}-{day:02d}"
    m = re.fullmatch(r"(\d{4})", s)
    if m:
        return f"{s}-01-01" if kind == "start" else f"{s}-12-31"
    return ""


def _is_public(record):
    return record.get("display") not in ("researchers_only", "closed")


def _convert_career(record, researcher, unmapped):
    from_raw = _text(record.get("from_date"))
    to_raw = _text(record.get("to_date"))
    if record.get("job_class"):
        unmapped.add("job_class")
    return {
        "institution": _localized(record.get("affiliation"))[0],
        "department": _localized(record.get("section"))[0],
        "position": _localized(record.get("job"))[0],
        "start_date_display": from_raw,
        "start_date": _date_value(from_raw, "start"),
        "end_date_display": "" if to_raw == "9999" else to_raw,
        "end_date": _date_value(to_raw, "end"),
        "remarks": "",
        "is_public": _is_public(record),
    }


def _convert_education(record, researcher, unmapped):
    from_raw = _text(record.get("from_date"))
    to_raw = _text(record.get("to_date"))
    school = _localized(_pick(record, "school_name", "affiliation", "institution", "name"))[0]
    remarks = ""
    if to_raw and to_raw != "9999":
        event_type, raw, kind = "卒業", to_raw, "end"
        if from_raw:
            remarks = f"researchmapから取り込み（在学期間：{from_raw}〜{to_raw}）"
    else:
        event_type, raw, kind = "入学", from_raw, "start"
        remarks = "researchmapから取り込み"
    return {
        "institution": school,
        "faculty": _localized(record.get("faculty"))[0],
        "department": _localized(record.get("department"))[0],
        "course": _localized(record.get("course"))[0],
        "event_type": event_type,
        "event_date_display": raw,
        "event_date": _date_value(raw, kind),
        "degree": "",
        "remarks": remarks,
        "is_public": _is_public(record),
    }


def _convert_societies(record, researcher, unmapped):
    name = _localized(_pick(record, "academic_society_name", "association_name", "organization_name",
                            "society_name", "name"))[0]
    return {
        "organization_name": name,
        "membership_type": "",
        "start_date": _date_value(record.get("from_date"), "start"),
        "end_date": _date_value(record.get("to_date"), "end"),
        "remarks": "",
        "is_public": _is_public(record),
    }


def _convert_teaching(record, researcher, unmapped):
    title = _localized(_pick(record, "teaching_title", "course_title", "subject",
                             "subject_name", "title"))[0]
    institution = _localized(_pick(record, "institution_name", "institution",
                                   "organization_name", "affiliation"))[0]
    if record.get("course_category") or record.get("teaching_category"):
        unmapped.add("teaching_category")
    return {
        "institution": institution,
        "faculty": "",
        "department": "",
        "course_name": title,
        "start_date": _date_value(record.get("from_date"), "start"),
        "end_date": _date_value(record.get("to_date"), "end"),
        "remarks": "",
        "is_public": _is_public(record),
    }


GRANT_ROLE_LABELS = {
    "principal_investigator": "代表者",
    "coinvestigator": "分担者",
    "coinvestigator_not_use_grants": "分担者",
}


def _convert_grants(record, researcher, unmapped):
    title = _localized(record.get("research_project_title"))[0]
    investigators = record.get("investigators")
    entries = []
    if isinstance(investigators, dict):
        entries = investigators.get("ja") or investigators.get("en") or []
    elif isinstance(investigators, list):
        entries = investigators
    role = ""
    members = []
    for entry in entries:
        if isinstance(entry, dict):
            name = _text(entry.get("name"))
            erole = GRANT_ROLE_LABELS.get(_text(entry.get("role")), "")
        else:
            name, erole = _text(entry), ""
        if not name:
            continue
        if edit.squash(name) == edit.squash(researcher.name_ja):
            role = erole
        else:
            members.append({"name": name, "role": erole})
    from_raw = _text(record.get("from_date"))
    to_raw = _text(record.get("to_date"))
    period = "–".join(p for p in (from_raw, "" if to_raw == "9999" else to_raw) if p)
    overall = record.get("overall_grant_amount")
    amount = None
    if isinstance(overall, dict):
        amount = overall.get("total_cost")
    if amount in (None, ""):
        amount = _pick(record, "total_amount", "amount")
    amount_text = _text(amount).replace(",", "")
    identifiers = _identifiers(record)
    grant_number = ""
    if identifiers.get("grant_number"):
        grant_number = identifiers["grant_number"][0]
    if not grant_number:
        grant_number = _text(_pick(record, "project_number", "grant_number",
                                   "research_project_number"))
    # 助成区分は category と対応させ、制度名 system_name は概要の冒頭に残す
    # （研究課題には備考項目がないため）
    system_name = _localized_text(record.get("system_name"))
    description = _localized_text(_pick(record, "description", "summary",
                                        "research_summary"))
    if system_name:
        description = f"制度名：{system_name}" + (f"\n{description}" if description else "")
    return {
        "grant_type": _localized_text(_pick(record, "category", "research_category",
                                            "program_name", "grant_type")),
        "research_title": title,
        "role": role,
        "grant_number": grant_number,
        "granting_organization": _localized_text(_pick(
            record, "offer_organization", "offering_institution",
            "providing_institution", "funding_agency", "granting_organization")),
        "collaborating_organization": _localized_text(record.get("institution_name")),
        "date_display": period,
        "start_date": _date_value(from_raw, "start"),
        "end_date": _date_value(to_raw, "end"),
        "amount": amount_text,
        "amount_unit": "円" if amount_text else "",
        "description": description,
        "results": "",
        "members": members,
        "is_public": _is_public(record),
    }


RECORD_CONVERTERS = {
    "research_experience": ("career", _convert_career),
    "education": ("education", _convert_education),
    "association_memberships": ("societies", _convert_societies),
    "teaching_experience": ("teaching", _convert_teaching),
    "research_projects": ("grants", _convert_grants),
}


def _convert_award(record):
    form = {"achievement_type": "AWARD", "subtitle": "", "publication_status": "",
            "publisher": "", "journal_name": "", "conference_name": "", "volume": "",
            "issue": "", "pages": "", "isbn": "", "doi": "", "url": "",
            "language": "", "remarks": "", "peer_reviewed": "", "display_order": ""}
    title, title_en = _localized(record.get("award_name"))
    form["title"] = title or title_en
    form["title_en"] = title_en if title else ""
    form["subtitle"] = _localized(record.get("award_title"))[0]
    form["abstract"] = _localized_text(record.get("description"))
    form["date_display"] = _text(record.get("award_date"))
    form["publisher"] = _localized(record.get("association"))[0]
    if _is_public(record):
        form["is_public"] = "1"
    names = _names(record.get("winners"))
    form["a_count"] = str(len(names))
    for i, name in enumerate(names):
        form[f"a{i}_name"] = name
        form[f"a{i}_person"] = ""
        form[f"a{i}_contrib"] = ""
        form[f"a{i}_order"] = str(i + 1)
    return form


def parse(text, researcher):
    """researchmap形式の文字列を検証し、プレビュー用の報告を返す。DBには書かない。"""
    report = {"fatal": None, "rows": [], "warnings": [],
              "summary": {"total": 0, "ok": 0, "duplicates": 0, "errors": 0,
                          "unsupported": 0}}
    records, fatal = _load_records(text)
    if fatal:
        report["fatal"] = fatal
        return report

    unmapped = set()
    existing_by_section = {"achievements": csv_io._existing_keys(researcher)}
    seen_by_section = {}
    rows = []
    for i, record in enumerate(records, start=1):
        row = _parse_record(record, researcher, i, unmapped)
        key = row.get("dup_key")
        if key:
            section = row["section"]
            if section not in existing_by_section:
                existing_by_section[section] = rcsv._existing_keys(row["_spec"], researcher)
            seen = seen_by_section.setdefault(section, set())
            if key in existing_by_section[section]:
                row["duplicate"] = "db"
            elif key in seen:
                row["duplicate"] = "file"
            else:
                seen.add(key)
        rows.append(row)
    report["rows"] = rows

    labels = [UNMAPPED_LABELS.get(k, "追加のURL" if k == "see_also" else "識別子（DOI・ISBN以外）")
              for k in sorted(unmapped)]
    if labels:
        report["warnings"].append(
            "次の項目は Gyoseki に対応先がないため、取り込みません："
            + "、".join(labels))

    summary = report["summary"]
    summary["total"] = len(rows)
    summary["unsupported"] = sum(1 for r in rows if r["section"] == "unsupported")
    summary["errors"] = sum(1 for r in rows if r["errors"])
    summary["duplicates"] = sum(1 for r in rows
                                 if not r["errors"] and r["duplicate"]
                                 and r["section"] != "unsupported")
    summary["ok"] = sum(1 for r in rows
                        if r["section"] != "unsupported" and not r["errors"]
                        and not r["duplicate"])
    return report


def commit(report, researcher, user, include_duplicates=False):
    """プレビュー済みの報告を取り込む。エラー行と未対応の種別は常に飛ばす。"""
    result = {"imported": 0, "skipped_duplicates": 0, "skipped_errors": 0,
              "skipped_unsupported": 0}
    for row in report["rows"]:
        if row["section"] == "unsupported":
            result["skipped_unsupported"] += 1
            continue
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


# ---------------------------------------------------------------- 書き出し

EXPORT_TYPES = {
    "PAPER": "published_papers",
    "PRESENTATION": "presentations",
    "BOOK": "books_etc",
    "REPORT": "misc",
    "OTHER": "misc",
    "AWARD": "awards",
}

ROLE_CODES = {label: code for code, label in ROLE_LABELS.items()}
LANGUAGE_CODES = {"日本語": "jpn", "英語": "eng", "jpn": "jpn", "eng": "eng"}
_ERA_OFFSETS = {"令和": 2018, "平成": 1988, "昭和": 1925, "大正": 1911, "明治": 1867}


def _wrap_record(record):
    """内部形式（@type 付き）を insert / merge の包みにする。

    insert.id と insert.user_id は付けない。@context と @type は出さない。
    """
    record = dict(record)
    rtype = record.pop("@type", "")
    record.pop("@context", None)
    return {"insert": {"type": rtype}, "merge": record}


def _to_iso_date(display):
    """日付表示（原表記）を、researchmap の yyyy / yyyy-mm / yyyy-mm-dd に変換する。

    変換できない場合は None を返す。
    """
    if not display:
        return None
    s = str(display).strip()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})(?:-(\d{1,2}))?", s)
    if m:
        year, month, day = int(m.group(1)), int(m.group(2)), m.group(3)
        return f"{year:04d}-{month:02d}-{int(day):02d}" if day else f"{year:04d}-{month:02d}"
    m = re.fullmatch(r"(\d{4})", s)
    if m:
        return s
    m = re.fullmatch(r"(\d{4})年(?:(\d{1,2})月)?(?:(\d{1,2})日)?", s)
    if m:
        return _format_date(int(m.group(1)), m.group(2), m.group(3))
    m = re.fullmatch(r"(令和|平成|昭和|大正|明治)(元|\d{1,2})年(?:(\d{1,2})月)?(?:(\d{1,2})日)?", s)
    if m:
        era_year = 1 if m.group(2) == "元" else int(m.group(2))
        year = _ERA_OFFSETS[m.group(1)] + era_year
        return _format_date(year, m.group(3), m.group(4))
    return None


def _format_date(year, month, day):
    if month and day:
        return f"{year:04d}-{int(month):02d}-{int(day):02d}"
    if month:
        return f"{year:04d}-{int(month):02d}"
    return f"{year:04d}"


def _localized_out(ja, en=""):
    result = {}
    if ja:
        result["ja"] = ja
    if en:
        result["en"] = en
    return result


def _export_record(a, researcher, notes):
    rtype = EXPORT_TYPES[normalize_type(a.achievement_type)]
    detail = a.detail
    record = {"@type": rtype}
    if rtype == "awards":
        record["award_name"] = _localized_out(a.title, a.title_en)
        if a.subtitle:
            record["award_title"] = _localized_out(a.subtitle)
        if a.abstract:
            record["description"] = _localized_out(a.abstract)
        iso = _to_iso_date(a.date_display)
        if a.date_display and iso is None:
            notes.append(f"日付を変換できませんでした：{a.title}（{a.date_display}）")
        if iso:
            record["award_date"] = iso
        if detail and detail.publisher:
            record["association"] = _localized_out(detail.publisher)
        winners = []
        for x in sorted(a.authors, key=lambda x: (x.author_order or 0, x.person_id or 0)):
            name = x.author_name_display or (x.person.name_ja if x.person else "")
            if name:
                winners.append({"name": name})
        if winners:
            record["winners"] = {"ja": winners}
        record["display"] = "disclosed" if a.is_public else "closed"
        return record

    title_field = TITLE_FIELDS[rtype]
    record[title_field] = _localized_out(a.title, a.title_en)
    authors = sorted(a.authors, key=lambda x: (x.author_order or 0, x.person_id or 0))
    names = []
    self_contribution = ""
    for x in authors:
        name = x.author_name_display or (x.person.name_ja if x.person else "")
        if not name:
            continue
        names.append(name)
        if edit.squash(name) == edit.squash(researcher.name_ja):
            self_contribution = x.contribution or ""
    author_field = AUTHOR_FIELDS[rtype]
    if names:
        record[author_field] = {"ja": [{"name": n} for n in names]}
    if a.abstract:
        record["description"] = _localized_out(a.abstract)

    iso = _to_iso_date(a.date_display)
    if a.date_display and iso is None:
        notes.append(f"日付を変換できませんでした：{a.title}（{a.date_display}）")
    if iso:
        record["publication_date"] = iso

    if detail:
        if detail.publisher:
            record["publisher"] = _localized_out(detail.publisher)
        if detail.journal_name and rtype in ("published_papers", "misc"):
            record["publication_name"] = _localized_out(detail.journal_name)
        if detail.conference_name and rtype == "presentations":
            record["event"] = _localized_out(detail.conference_name)
        if detail.volume:
            record["volume"] = detail.volume
        if detail.issue:
            record["number"] = detail.issue
        if detail.pages:
            parts = re.split(r"[-–]", detail.pages, maxsplit=1)
            record["starting_page"] = parts[0].strip()
            if len(parts) > 1 and parts[1].strip():
                record["ending_page"] = parts[1].strip()
        identifiers = {}
        if detail.doi:
            identifiers["doi"] = [detail.doi]
        if detail.isbn:
            identifiers["isbn"] = [detail.isbn]
        if identifiers:
            record["identifiers"] = identifiers
        if detail.url:
            record["see_also"] = [{"@id": detail.url}]
        language = LANGUAGE_CODES.get((detail.language or "").strip())
        if language:
            record["languages"] = [language]
    if a.peer_reviewed is not None:
        record["referee"] = bool(a.peer_reviewed)
    record["display"] = "disclosed" if a.is_public else "closed"
    if rtype == "misc" and normalize_type(a.achievement_type) == "REPORT":
        record["published_paper_type"] = "research_report"
    if rtype == "books_etc":
        role = ROLE_CODES.get(self_contribution)
        if role:
            record["book_owner_role"] = role
    return record


def export_jsonl(researcher):
    """業績を researchmap 形式の JSONL にする。(本文, 注意の並び) を返す。"""
    achievements = db.session.execute(
        db.select(Achievement)
        .options(joinedload(Achievement.detail), selectinload(Achievement.authors))
        .where(Achievement.researcher_id == researcher.researcher_id,
               Achievement.deleted_at.is_(None))
    ).unique().scalars().all()
    achievements.sort(key=lambda a: (a.display_order or 0, a.achievement_id))

    notes = []
    lines = []
    skipped = {}
    for a in achievements:
        if normalize_type(a.achievement_type) not in EXPORT_TYPES:
            skipped[a.achievement_type] = skipped.get(a.achievement_type, 0) + 1
            continue
        # 出版年月がない論文は書き出さない。researchmap側で必須項目のため、
        # 未刊行の論文を含めると整合性チェックがエラーになる
        # （2026年12月11日の実地確認による）。
        if (EXPORT_TYPES[normalize_type(a.achievement_type)] == "published_papers"
                and _to_iso_date(a.date_display) is None):
            notes.append(f"出版年月がないため書き出しませんでした：{a.title}")
            continue
        lines.append(json.dumps(_wrap_record(_export_record(a, researcher, notes)),
                                ensure_ascii=False))
    for code, count in skipped.items():
        notes.append(f"書き出しの対象外の分類がありました：{code}（{count}件）")

    # 研究課題は書き出さない。researchmap側に登録済みの課題と類似判定され、
    # IDなしでは「類似のデータが見つかったため更新できません」という
    # エラーになることが実地確認（2026年12月11日）で分かったためである。
    for slug, builder in RECORD_EXPORTS.items():
        if slug == "grants":
            continue
        spec = rec.get_spec(slug)
        rows = db.session.execute(
            db.select(spec.model).where(
                spec.model.researcher_id == researcher.researcher_id,
                spec.model.deleted_at.is_(None))
        ).scalars().all()
        rows.sort(key=spec.sort_key)
        if slug == "education" and rows:
            notes.append("学歴の区分と学位は、researchmap側に対応項目がないため書き出しません。")
        for row in rows:
            lines.append(json.dumps(_wrap_record(builder(row, researcher, notes)),
                                    ensure_ascii=False))
    return "\n".join(lines) + ("\n" if lines else ""), notes


def _ym(value):
    return value.strftime("%Y-%m") if value else None


def _put(record, key, value):
    if value not in (None, "", {}):
        record[key] = value


def _export_career(row, researcher, notes):
    record = {"@type": "research_experience"}
    _put(record, "affiliation", _localized_out(row.institution))
    _put(record, "section", _localized_out(row.department))
    _put(record, "job", _localized_out(row.position))
    _put(record, "from_date", _ym(row.start_date))
    record["to_date"] = _ym(row.end_date) or "9999"
    record["display"] = "disclosed" if row.is_public else "closed"
    return record


def _export_education(row, researcher, notes):
    record = {"@type": "education"}
    _put(record, "affiliation", _localized_out(row.institution))
    _put(record, "faculty", _localized_out(row.faculty))
    _put(record, "department", _localized_out(row.department))
    _put(record, "course", _localized_out(getattr(row, "course", "")))
    _put(record, "to_date", _ym(row.event_date))
    record["display"] = "disclosed" if row.is_public else "closed"
    return record


def _export_societies(row, researcher, notes):
    record = {"@type": "association_memberships"}
    _put(record, "academic_society_name", _localized_out(row.organization_name))
    _put(record, "from_date", _ym(row.start_date))
    record["to_date"] = _ym(row.end_date) or "9999"
    record["display"] = "disclosed" if row.is_public else "closed"
    return record


def _export_teaching(row, researcher, notes):
    record = {"@type": "teaching_experience"}
    _put(record, "subject_name", _localized_out(row.course_name))
    _put(record, "institution_name", _localized_out(row.institution))
    _put(record, "from_date", _ym(row.start_date))
    record["to_date"] = _ym(row.end_date) or "9999"
    record["display"] = "disclosed" if row.is_public else "closed"
    return record


GRANT_ROLE_CODES = {label: code for code, label in GRANT_ROLE_LABELS.items()}


def _export_grants(row, researcher, notes):
    record = {"@type": "research_projects"}
    _put(record, "research_project_title", _localized_out(row.research_title))
    investigators = [{"name": researcher.name_ja}]
    self_role = GRANT_ROLE_CODES.get(row.role or "")
    if self_role:
        investigators[0]["role"] = self_role
    spec = rec.get_spec("grants")
    cs = spec.children[0]
    for member in rec.child_rows(cs, row, spec):
        entry = {"name": getattr(member, cs.name_field)}
        code = GRANT_ROLE_CODES.get(getattr(member, cs.role_field) or "")
        if code:
            entry["role"] = code
        investigators.append(entry)
    record["investigators"] = {"ja": investigators}
    _put(record, "offer_organization", _localized_out(row.granting_organization))
    # 助成区分は category へ書く。制度名 system_name は書き戻さない
    _put(record, "category", _localized_out(row.grant_type))
    _put(record, "institution_name",
         _localized_out(getattr(row, "collaborating_organization", "")))
    _put(record, "from_date", _ym(row.start_date))
    # 研究課題では to_date の「9999」（現在まで）が受け付けられないため、
    # 終了年月が不明な場合は項目自体を出さない
    _put(record, "to_date", _ym(row.end_date))
    if row.amount is not None:
        record["overall_grant_amount"] = {"total_cost": int(row.amount)}
    if getattr(row, "grant_number", ""):
        record["identifiers"] = {"grant_number": [row.grant_number]}
    _put(record, "description", _localized_out(row.description))
    record["display"] = "disclosed" if row.is_public else "closed"
    return record


RECORD_EXPORTS = {
    "career": _export_career,
    "education": _export_education,
    "societies": _export_societies,
    "teaching": _export_teaching,
    "grants": _export_grants,
}

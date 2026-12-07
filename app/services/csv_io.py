# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""業績のCSV入出力（第1段階）。

方針:
  - 形式は設計案（docs/Gyoseki-CSV入出力-設計案.md）に従う。日付は原表記
    （date_display）が正本で、開始日・終了日は扱わない（画面の保存処理と同方針）。
    担当部分の状態と単著も、保存処理が自動で決めるため列にしない。
  - 検証と保存は、画面と同じ achievement_edit.parse_form / save を使う。
    CSV独自の検証を持たないことで、画面と取り込みの食い違いを防ぐ。
  - 取り込みはプレビュー（parse）→確定（commit）の2段階。commit は
    重複（分類・題名・日付表示が一致）を既定で飛ばす。
"""
import csv
import io
import re

from sqlalchemy.orm import joinedload, selectinload

from app.extensions import db
from app.models import Achievement, AchievementAuthor
from app.services import achievement_edit as edit
from app.services.publications import normalize_type, type_catalog
from app.services.wareki import parse_display_date

# (見出し, 対応するフォーム項目) — フォーム項目が None の列は特殊処理
COLUMNS = [
    ("分類", "achievement_type"),
    ("題名", "title"),
    ("副題", "subtitle"),
    ("題名（英語）", "title_en"),
    ("日付表示", "date_display"),
    ("著者", None),
    ("本人担当部分", None),
    ("状態", "publication_status"),
    ("概要", "abstract"),
    ("査読", None),
    ("公開", None),
    ("表示順", "display_order"),
    ("出版社・発行元", "publisher"),
    ("雑誌名", "journal_name"),
    ("会議名", "conference_name"),
    ("巻", "volume"),
    ("号", "issue"),
    ("ページ", "pages"),
    ("ISBN", "isbn"),
    ("DOI", "doi"),
    ("URL", "url"),
    ("言語", "language"),
    ("備考", "remarks"),
]
HEADERS = [name for name, _ in COLUMNS]
REQUIRED_HEADERS = ["分類", "題名", "日付表示"]

_TRUE_WORDS = {"1", "有", "あり", "○", "はい", "yes", "true", "公開"}
_FALSE_WORDS = {"0", "無", "なし", "×", "いいえ", "no", "false", "非公開"}


def _bool_cell(value):
    """真偽の表記を True / False / None（空欄）にそろえる。解釈できなければ "invalid"。"""
    v = (value or "").strip()
    if not v:
        return None
    if v in _TRUE_WORDS:
        return True
    if v in _FALSE_WORDS:
        return False
    return "invalid"


def decode(data):
    """バイト列を文字列にする。(文字列, 文字コード名) を返す。"""
    for enc in ("utf-8-sig", "cp932"):
        try:
            return data.decode(enc), enc
        except UnicodeDecodeError:
            continue
    raise ValueError("文字コードを判別できませんでした（UTF-8 か Shift_JIS のファイルにしてください）。")


def split_authors(text):
    """著者の並びを分解する。「; 」区切りを標準とし、「、」区切りも読み取る。"""
    v = (text or "").strip()
    if not v:
        return []
    if ";" in v or "；" in v:
        parts = re.split(r"[;；]", v)
    elif "、" in v:
        parts = v.split("、")
    else:
        parts = [v]
    return [p.strip() for p in parts if p.strip()]


# ---------------------------------------------------------------- 取り込み

def _existing_keys(researcher):
    rows = db.session.execute(
        db.select(Achievement.achievement_type, Achievement.title, Achievement.date_display)
        .where(Achievement.researcher_id == researcher.researcher_id,
               Achievement.deleted_at.is_(None))
    ).all()
    return {(normalize_type(t), title, disp or "") for t, title, disp in rows}


def _parse_row(cell, researcher, line_no):
    row = {"line_no": line_no, "title": (cell.get("題名") or "").strip(),
           "errors": [], "warnings": [], "duplicate": None, "new_persons": []}
    authors = split_authors(cell.get("著者"))

    contribution = (cell.get("本人担当部分") or "").strip()
    contrib_map = {}
    if contribution:
        self_name = next(
            (a for a in authors if edit.squash(a) == edit.squash(researcher.name_ja)), None)
        if self_name is None:
            row["warnings"].append(
                "本人担当部分がありますが、著者に本人の名前がありません（担当部分は取り込みません）。")
        else:
            contrib_map[self_name] = contribution

    peer = _bool_cell(cell.get("査読"))
    if peer == "invalid":
        row["errors"].append("査読の値が解釈できません（有・無で書いてください）。")
        peer = None
    public = _bool_cell(cell.get("公開"))
    if public == "invalid":
        row["errors"].append("公開の値が解釈できません（公開・非公開、または有・無で書いてください）。")
        public = None

    form = {}
    for header, field in COLUMNS:
        if field:
            form[field] = (cell.get(header) or "").strip()
    form["peer_reviewed"] = "" if peer is None else ("1" if peer else "0")
    if public:
        form["is_public"] = "1"
    form["a_count"] = str(len(authors))
    for i, name in enumerate(authors):
        form[f"a{i}_name"] = name
        form[f"a{i}_person"] = ""
        form[f"a{i}_contrib"] = contrib_map.get(name, "")
        form[f"a{i}_order"] = str(i + 1)

    values, screen, errors = edit.parse_form(form)
    for msg in errors.values():
        if msg not in row["errors"]:
            row["errors"].append(msg)
    row["values"] = values
    row["screen_authors"] = screen["authors"]

    if not row["errors"]:
        row["dup_key"] = (values["achievement_type"], values["title"], values["date_display"])
        row["new_persons"] = [a for a in authors if edit.find_person(a) is None]
        if parse_display_date(values["date_display"]) is None:
            row["warnings"].append("日付表示から年月を読み取れません（一覧の並びでは末尾になります）。")
    return row


def parse(text, researcher):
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
    missing = [h for h in REQUIRED_HEADERS if h not in header]
    if missing:
        report["fatal"] = "必須の列がありません：" + "、".join(missing)
        return report
    unknown = [h for h in header if h and h not in HEADERS]
    if unknown:
        report["warnings"].append("知らない列は無視します：" + "、".join(unknown))
    index = {h: i for i, h in enumerate(header) if h in HEADERS}

    existing = _existing_keys(researcher)
    seen = {}
    for line_no, raw in enumerate(reader, start=2):
        if not raw or all(not c.strip() for c in raw):
            continue
        cell = {h: (raw[i] if i < len(raw) else "") for h, i in index.items()}
        row = _parse_row(cell, researcher, line_no)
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
        edit.save(None, row["values"], row["screen_authors"], researcher, user)
        result["imported"] += 1
    return result


# ---------------------------------------------------------------- 書き出し

def export_csv(researcher):
    """現在の業績を、取り込みと同じ形式のCSV文字列にする。"""
    catalog = type_catalog()
    names = dict(catalog)
    rank = {code: i for i, (code, _name) in enumerate(catalog)}

    achievements = db.session.execute(
        db.select(Achievement)
        .options(joinedload(Achievement.detail),
                 selectinload(Achievement.authors).joinedload(AchievementAuthor.person))
        .where(Achievement.researcher_id == researcher.researcher_id,
               Achievement.deleted_at.is_(None))
    ).scalars().unique().all()
    achievements.sort(key=lambda a: (
        rank.get(normalize_type(a.achievement_type), len(rank)),
        a.display_order or 0, a.achievement_id))

    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(HEADERS)
    for a in achievements:
        writer.writerow(_export_row(a, researcher, names))
    return buf.getvalue()


def _export_row(a, researcher, names):
    detail = a.detail
    author_names = []
    self_contribution = ""
    for author in a.authors:
        name = author.author_name_display or (author.person.name_ja if author.person else "")
        if not name:
            continue
        author_names.append(name)
        if edit.squash(name) == edit.squash(researcher.name_ja):
            self_contribution = author.contribution or ""

    values = {
        "分類": names.get(normalize_type(a.achievement_type), a.achievement_type or ""),
        "題名": a.title or "",
        "副題": a.subtitle or "",
        "題名（英語）": a.title_en or "",
        "日付表示": a.date_display or "",
        "著者": "; ".join(author_names),
        "本人担当部分": self_contribution,
        "状態": a.publication_status or "",
        "概要": a.abstract or "",
        "査読": "" if a.peer_reviewed is None else ("有" if a.peer_reviewed else "無"),
        "公開": "公開" if a.is_public else "非公開",
        "表示順": str(a.display_order or ""),
        "出版社・発行元": detail.publisher if detail else "",
        "雑誌名": detail.journal_name if detail else "",
        "会議名": detail.conference_name if detail else "",
        "巻": detail.volume if detail else "",
        "号": detail.issue if detail else "",
        "ページ": detail.pages if detail else "",
        "ISBN": detail.isbn if detail else "",
        "DOI": detail.doi if detail else "",
        "URL": detail.url if detail else "",
        "言語": detail.language if detail else "",
        "備考": detail.remarks if detail else "",
    }
    return [values.get(h) or "" for h in HEADERS]


# ---------------------------------------------------------------- テンプレート

_EXAMPLE = {
    "分類": "学術論文",
    "題名": "（記入例）この行は削除してから取り込んでください",
    "日付表示": "令和7年4月",
    "著者": "山田 太郎; 佐藤 花子",
    "本人担当部分": "すべて",
    "雑誌名": "○○学会誌",
    "巻": "12",
    "号": "2",
    "ページ": "34-41",
    "査読": "有",
    "公開": "非公開",
}


def template_csv():
    """見出しと記入例1行のCSV文字列を返す。"""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(HEADERS)
    writer.writerow([_EXAMPLE.get(h, "") for h in HEADERS])
    return buf.getvalue()

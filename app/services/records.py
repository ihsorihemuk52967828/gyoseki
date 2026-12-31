# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""その他の記録（経歴・学歴・資格・学会・担当授業・社会貢献）の追加・編集・削除（段階2）。

表ごとの違いは RecordSpec（設定）で表し、画面と処理は共通の部品を使う。
方針は業績の編集（achievement_edit.py）と同じ:
  - 入力は検証してから保存する。原表記（*_display）と構造化した日付は、別々に保存する。
  - 削除は論理削除（deleted_at）。復元できる。
  - すべての変更を audit_logs に、変更前後の内容つきで記録する。
  - 同時に更新された場合は上書きしない（updated_at を版の印として照合する）。
  - 日付の運用規則（開始は月初・終了は月末）と、原表記との食い違いは「注意」として知らせる
    （保存は止めない）。
"""
import calendar
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Callable, Optional

from app.extensions import db
from app.models import (
    AuditLog,
    CareerRecord,
    EducationRecord,
    Qualification,
    SocialActivity,
    SocialActivityCategory,
    SocietyMembership,
    TeachingAssignment,
)
from app.models.education import (
    EducationActivity,
    EducationActivityCategory,
    EducationActivityCategoryLink,
)
from app.models.grants import ResearchGrant, ResearchGrantMember
from app.models import Person
from app.services.achievement_edit import _clean as _clean_text
from app.services.achievement_edit import find_person
from app.services.wareki import parse_display_date


@dataclass
class Field:
    name: str
    label: str
    kind: str = "text"             # text | textarea | date | select | decimal
    required: bool = False
    max_length: Optional[int] = None
    help: str = ""
    placeholder: str = ""
    wide: bool = False
    options: Optional[Callable[[], list]] = None     # select 用: [(値, 表示名), ...]
    suggestions: tuple = ()                           # text 用: 入力候補（datalist）


@dataclass
class MultiSpec:
    """複数選択（多対多のリンク表）。例：教育活動と分類。"""
    name: str
    label: str
    link_model: type
    self_key: str
    other_key: str
    options: Callable[[], list]
    required: bool = False
    help: str = ""


@dataclass
class ChildSpec:
    """1件に複数ぶら下がる行（人物つき）。例：研究助成の共同研究者。"""
    name: str
    label: str
    model: type
    fk: str
    pk: str
    name_field: str
    name_max: int
    role_field: str
    role_max: int
    role_label: str = "役割"
    help: str = ""


@dataclass
class DateRule:
    """日付の運用規則。edge は "start"（月初）・"end"（月末）、または値から決める関数。"""
    date_field: str
    edge: object                   # "start" | "end" | Callable[[dict], Optional[str]]
    display_field: Optional[str] = None
    label: str = ""


@dataclass
class RecordSpec:
    slug: str
    title: str
    model: type
    pk: str
    fields: list
    columns: list                  # [(見出し, 行から文字列を返す関数)]
    search: tuple                  # キーワード検索の対象の項目名
    sort_key: Callable             # 行 → 並べ替えの鍵
    date_rules: list = field(default_factory=list)
    note: str = ""
    multis: list = field(default_factory=list)
    children: list = field(default_factory=list)

    @property
    def table(self):
        return self.model.__tablename__

    def field(self, name):
        return next(f for f in self.fields if f.name == name)


# ------------------------------------------------------------------ 表示・並べ替えの補助

def _date_text(value):
    return value.isoformat() if value else ""


def _range_text(display_start, start, display_end, end):
    left = display_start or _date_text(start)
    right = display_end or _date_text(end)
    return f"{left or '—'} ～ {right or '—'}"


def _by_date_then_order(date_attr):
    def key(row):
        value = getattr(row, date_attr, None)
        return (value is None, value or date.min, row.display_order or 0, getattr(row, row.__mapper__.primary_key[0].key))
    return key


def _event_edge(values):
    """学歴：入学・進学などは月初、卒業・修了・退学などは月末。それ以外は規則なし。"""
    event = (values.get("event_type") or "").strip()
    if event in ("入学", "進学", "編入学"):
        return "start"
    if event in ("卒業", "修了", "退学", "中途退学", "卒業見込"):
        return "end"
    return None


def _social_categories():
    rows = db.session.execute(
        db.select(SocialActivityCategory)
        .where(SocialActivityCategory.is_active == 1)
        .order_by(SocialActivityCategory.display_order, SocialActivityCategory.category_id)
    ).scalars().all()
    return [(str(c.category_id), c.category_name) for c in rows]


def _education_categories():
    rows = db.session.execute(
        db.select(EducationActivityCategory)
        .where(EducationActivityCategory.is_active == 1)
        .order_by(EducationActivityCategory.display_order, EducationActivityCategory.category_id)
    ).scalars().all()
    return [(str(c.category_id), f"{c.category_code} {c.category_name}") for c in rows]


# ------------------------------------------------------------------ 表ごとの設定

SPECS = {}


def _register(spec):
    SPECS[spec.slug] = spec


_register(RecordSpec(
    slug="career", title="経歴", model=CareerRecord, pk="career_id",
    fields=[
        Field("institution", "機関", required=True, max_length=200),
        Field("department", "部局", max_length=200),
        Field("position", "職名", max_length=200),
        Field("start_date_display", "開始（原表記）", max_length=100, placeholder="例：平成19年4月"),
        Field("start_date", "開始日", kind="date", help="開始は月初日にそろえます（例：2007-04-01）"),
        Field("end_date_display", "終了（原表記）", max_length=100, placeholder="例：令和8年3月31日"),
        Field("end_date", "終了日", kind="date", help="終了は月末日にそろえます（例：2026-03-31）"),
        Field("remarks", "備考", kind="textarea", wide=True),
    ],
    columns=[
        ("期間", lambda r: _range_text(r.start_date_display, r.start_date, r.end_date_display, r.end_date)),
        ("機関", lambda r: r.institution),
        ("部局", lambda r: r.department or ""),
        ("職名", lambda r: r.position or ""),
    ],
    search=("institution", "department", "position", "remarks"),
    sort_key=_by_date_then_order("start_date"),
    date_rules=[
        DateRule("start_date", "start", "start_date_display", "開始日"),
        DateRule("end_date", "end", "end_date_display", "終了日"),
    ],
))

_register(RecordSpec(
    slug="education", title="学歴", model=EducationRecord, pk="education_id",
    fields=[
        Field("institution", "学校", required=True, max_length=200),
        Field("faculty", "学部", max_length=200),
        Field("department", "学科・専攻", max_length=200),
        Field("course", "課程", max_length=200),
        Field("event_type", "区分", required=True, max_length=50,
              suggestions=("入学", "卒業", "進学", "修了", "退学"), help="入学・卒業・進学・修了・退学など"),
        Field("event_date_display", "日付（原表記）", max_length=100, placeholder="例：昭和59年3月"),
        Field("event_date", "日付", kind="date",
              help="入学・進学は月初日、卒業・修了・退学は月末日にそろえます"),
        Field("degree", "学位", max_length=200),
        Field("remarks", "備考", kind="textarea", wide=True),
    ],
    columns=[
        ("日付", lambda r: r.event_date_display or _date_text(r.event_date) or "—"),
        ("学校", lambda r: r.institution),
        ("区分", lambda r: r.event_type),
        ("学位", lambda r: r.degree or ""),
    ],
    search=("institution", "faculty", "department", "event_type", "degree", "remarks"),
    sort_key=_by_date_then_order("event_date"),
    date_rules=[DateRule("event_date", _event_edge, "event_date_display", "日付")],
))

_register(RecordSpec(
    slug="qualifications", title="資格・免許", model=Qualification, pk="qualification_id",
    fields=[
        Field("qualification_name", "資格・免許の名称", required=True, max_length=200, wide=True),
        Field("date_display", "取得（原表記）", max_length=100, placeholder="例：昭和59年3月"),
        Field("acquired_date", "取得日", kind="date", help="月初日にそろえます"),
        Field("registration_number", "登録番号", max_length=100),
        Field("issuer", "発行者", max_length=200),
        Field("remarks", "備考", kind="textarea", wide=True),
    ],
    columns=[
        ("取得", lambda r: r.date_display or _date_text(r.acquired_date) or "—"),
        ("名称", lambda r: r.qualification_name),
        ("登録番号", lambda r: r.registration_number or ""),
    ],
    search=("qualification_name", "registration_number", "issuer", "remarks"),
    sort_key=_by_date_then_order("acquired_date"),
    date_rules=[DateRule("acquired_date", "start", "date_display", "取得日")],
))

_register(RecordSpec(
    slug="societies", title="学会・団体", model=SocietyMembership, pk="membership_id",
    fields=[
        Field("organization_name", "学会・団体名", required=True, max_length=200, wide=True),
        Field("membership_type", "区分", max_length=100, suggestions=("会員", "正会員", "発起人", "理事", "評議員")),
        Field("start_date", "入会日", kind="date", help="月初日にそろえます"),
        Field("end_date", "退会日", kind="date", help="月末日にそろえます（例：2026-03-31）"),
        Field("remarks", "備考", kind="textarea", wide=True),
    ],
    columns=[
        ("学会・団体", lambda r: r.organization_name),
        ("区分", lambda r: r.membership_type or ""),
        ("入会", lambda r: _date_text(r.start_date) or "—"),
        ("退会", lambda r: _date_text(r.end_date) or "—"),
    ],
    search=("organization_name", "membership_type", "remarks"),
    sort_key=lambda r: (r.display_order or 0, r.membership_id),
    date_rules=[DateRule("start_date", "start", None, "入会日"), DateRule("end_date", "end", None, "退会日")],
))

_register(RecordSpec(
    slug="teaching", title="担当授業", model=TeachingAssignment, pk="teaching_id",
    fields=[
        Field("institution", "機関", required=True, max_length=200),
        Field("faculty", "学部", max_length=200),
        Field("department", "学科・専攻", max_length=200),
        Field("course_name", "授業名", required=True, max_length=200, wide=True),
        Field("start_date", "開始日", kind="date", help="月初日にそろえます（例：2007-04-01）"),
        Field("end_date", "終了日", kind="date", help="月末日にそろえます（例：2026-03-31）"),
        Field("remarks", "備考", kind="textarea", wide=True),
    ],
    columns=[
        ("機関", lambda r: r.institution),
        ("授業名", lambda r: r.course_name),
        ("期間", lambda r: f"{_date_text(r.start_date) or '—'} ～ {_date_text(r.end_date) or '—'}"),
    ],
    search=("institution", "faculty", "department", "course_name", "remarks"),
    sort_key=_by_date_then_order("start_date"),
    date_rules=[DateRule("start_date", "start", None, "開始日"), DateRule("end_date", "end", None, "終了日")],
))

_register(RecordSpec(
    slug="social", title="社会貢献", model=SocialActivity, pk="social_activity_id",
    fields=[
        Field("category_id", "分類", kind="select", required=True, options=_social_categories),
        Field("title", "題名・活動名", required=True, max_length=500, wide=True),
        Field("organizer", "主催・依頼元", max_length=300),
        Field("date_display", "日付（原表記）", max_length=100, placeholder="例：平成20年5月"),
        Field("start_date", "開始日", kind="date", help="月初日にそろえます"),
        Field("end_date", "終了日", kind="date", help="月末日にそろえます"),
        Field("description", "内容", kind="textarea", wide=True),
    ],
    columns=[
        ("日付", lambda r: r.date_display or _date_text(r.start_date) or "—"),
        ("分類", lambda r: r.category.category_name if r.category else ""),
        ("題名・活動名", lambda r: r.title),
        ("主催・依頼元", lambda r: r.organizer or ""),
    ],
    search=("title", "organizer", "description"),
    sort_key=_by_date_then_order("start_date"),
    date_rules=[DateRule("start_date", "start", None, "開始日"), DateRule("end_date", "end", None, "終了日")],
))


_register(RecordSpec(
    slug="education_activity", title="教育活動", model=EducationActivity, pk="activity_id",
    fields=[
        Field("title", "題名・活動名", required=True, max_length=500, wide=True),
        Field("date_display", "日付（原表記）", max_length=500, wide=True,
              placeholder="例：平成12年4月〜現在に至る"),
        Field("start_date", "開始日", kind="date", help="月初日にそろえます"),
        Field("end_date", "終了日", kind="date", help="月末日にそろえます"),
        Field("description", "概要", kind="textarea", wide=True),
    ],
    columns=[
        ("日付", lambda r: r.date_display or _date_text(r.start_date) or "—"),
        ("分類", lambda r: "・".join(l.category.category_code for l in sorted(
            r.category_links, key=lambda l: l.category.display_order))),
        ("題名・活動名", lambda r: r.title),
    ],
    search=("title", "date_display", "description"),
    sort_key=_by_date_then_order("start_date"),
    date_rules=[DateRule("start_date", "start", None, "開始日"), DateRule("end_date", "end", None, "終了日")],
    multis=[MultiSpec(
        "categories", "分類（1つ以上を選んでください。複数選択もできます）",
        EducationActivityCategoryLink, "activity_id", "category_id", _education_categories, required=True,
        help="教員業績調書では、選んだ分類の欄に出力されます。複数選ぶと、それぞれの欄に重複して出ます。")],
))

_register(RecordSpec(
    slug="grants", title="研究助成", model=ResearchGrant, pk="grant_id",
    fields=[
        Field("grant_type", "種類・種目", required=True, max_length=50, wide=True,
              suggestions=("科学研究費補助金（基盤研究A）", "科学研究費補助金（基盤研究B）",
                           "科学研究費補助金（基盤研究C）", "科学研究費補助金（若手研究）",
                           "科学研究費補助金（挑戦的研究）", "共同研究", "受託研究", "寄附金", "その他"),
              help="教員業績調書の区分（科学研究費補助金等／共同研究／受託研究／寄附金／その他）に使います"),
        Field("research_title", "研究テーマ", required=True, max_length=500, wide=True),
        Field("role", "代表者・分担者の別", max_length=50, suggestions=("代表者", "分担者", "単独")),
        Field("grant_number", "課題番号", max_length=100),
        Field("granting_organization", "交付機関", max_length=300),
        Field("collaborating_organization", "共同研究機関等", max_length=500),
        Field("date_display", "期間（原表記）", max_length=100, placeholder="例：2005–2007年度"),
        Field("start_date", "開始日", kind="date", help="月初日にそろえます"),
        Field("end_date", "終了日", kind="date", help="月末日にそろえます"),
        Field("amount", "金額", kind="decimal", help="数字のみ（カンマは入れても構いません）"),
        Field("amount_unit", "金額の単位", max_length=20, suggestions=("円", "千円", "万円")),
        Field("description", "概要", kind="textarea", wide=True),
        Field("results", "成果", kind="textarea", wide=True),
    ],
    columns=[
        ("期間", lambda r: r.date_display or _range_text(None, r.start_date, None, r.end_date)),
        ("種類・種目", lambda r: r.grant_type),
        ("研究テーマ", lambda r: r.research_title),
        ("役割", lambda r: r.role or ""),
    ],
    search=("grant_type", "research_title", "role", "grant_number", "granting_organization",
            "collaborating_organization", "description", "results"),
    sort_key=_by_date_then_order("start_date"),
    date_rules=[DateRule("start_date", "start", None, "開始日"), DateRule("end_date", "end", None, "終了日")],
    children=[ChildSpec(
        "members", "共同研究者", ResearchGrantMember, "grant_id", "grant_member_id",
        "person_name", 200, "member_role", 100, role_label="役割",
        help="「順」の小さい順に並びます。教員業績調書の「概要・成果・金額」に、共同研究者の氏名を出力するために使います。")],
))


# ------------------------------------------------------------------ 取得・一覧

def get_spec(slug):
    return SPECS.get(slug)


def pk_value(spec, record):
    return getattr(record, spec.pk)


def count_all(spec, researcher_id=None):
    query = db.select(db.func.count()).select_from(spec.model).where(spec.model.deleted_at.is_(None))
    if researcher_id is not None:
        query = query.where(spec.model.researcher_id == researcher_id)
    return db.session.execute(query).scalar_one()


def list_rows(spec, *, keyword=None, public=None, deleted=False, researcher_id=None):
    model = spec.model
    condition = model.deleted_at.is_not(None) if deleted else model.deleted_at.is_(None)
    query = db.select(model).where(condition)
    if researcher_id is not None:
        query = query.where(model.researcher_id == researcher_id)
    rows = db.session.execute(query).scalars().all()

    result = []
    for row in rows:
        if public == "1" and not row.is_public:
            continue
        if public == "0" and row.is_public:
            continue
        if keyword:
            haystack = " ".join(str(getattr(row, name) or "") for name in spec.search).lower()
            if keyword.lower() not in haystack:
                continue
        result.append(row)

    result.sort(key=spec.sort_key)
    return result


# ------------------------------------------------------------------ 画面用の値

def blank_form(spec):
    return {"fields": {f.name: "" for f in spec.fields}, "display_order": "",
            "is_public": False, "version": "", "errors": {},
            "multis": {m.name: [] for m in spec.multis},
            "children": {c.name: [] for c in spec.children}}


def _decimal_text(value):
    """金額などを、フォームに入れる文字列にする（末尾の .00 は付けない）。"""
    if value == value.to_integral_value():
        return str(int(value))
    return format(value.normalize(), "f")


def _blank_child(order=""):
    return {"id": "", "person_id": "", "name": "", "role": "", "order": order, "delete": False}


def pad_children(form, count):
    """追加用の空の行を足す。"""
    for rows in form["children"].values():
        rows.extend(_blank_child() for _ in range(count))
    return form


def linked_ids(spec, multi, record):
    rows = db.session.execute(
        db.select(getattr(multi.link_model, multi.other_key))
        .where(getattr(multi.link_model, multi.self_key) == pk_value(spec, record))
    ).scalars().all()
    return sorted(str(r) for r in rows)


def child_rows(cs, record, spec):
    model = cs.model
    return db.session.execute(
        db.select(model).where(getattr(model, cs.fk) == pk_value(spec, record))
        .order_by(model.display_order, getattr(model, cs.pk))
    ).scalars().all()


def form_from_record(spec, record):
    form = blank_form(spec)
    for f in spec.fields:
        value = getattr(record, f.name)
        if value is None:
            text = ""
        elif isinstance(value, date):
            text = value.isoformat()
        elif isinstance(value, Decimal):
            text = _decimal_text(value)
        else:
            text = str(value)
        form["fields"][f.name] = text
    form["display_order"] = str(record.display_order or 0)
    form["is_public"] = bool(record.is_public)
    form["version"] = version_of(record)
    for m in spec.multis:
        form["multis"][m.name] = linked_ids(spec, m, record)
    for cs in spec.children:
        form["children"][cs.name] = [
            {"id": str(getattr(row, cs.pk)), "person_id": "" if row.person_id is None else str(row.person_id),
             "name": getattr(row, cs.name_field) or "", "role": getattr(row, cs.role_field) or "",
             "order": str(index), "delete": False}
            for index, row in enumerate(child_rows(cs, record, spec), start=1)
        ]
    return form


def version_of(record):
    return record.updated_at.isoformat() if record.updated_at else ""


# ------------------------------------------------------------------ 検証

def _parse_decimal(raw):
    """金額。カンマと全角数字を許し、0以上・小数2桁まで・整数13桁までの、通常の書き方だけを受け付ける。

    指数表記（1e3）や NaN などは受け付けない。
    """
    text = raw.translate(str.maketrans("０１２３４５６７８９，．", "0123456789,.")).replace(",", "").replace(" ", "")
    if not re.fullmatch(r"\d{1,13}(\.\d{1,2})?", text):
        raise InvalidOperation
    return Decimal(text).quantize(Decimal("0.01"))


def parse_form(spec, form):
    """request.form を検証する。(型を整えた値, 画面用の辞書, エラー) を返す。"""
    errors = {}
    values = {}
    shown = {}

    for f in spec.fields:
        raw = _clean_text(form.get(f.name))
        shown[f.name] = raw

        if f.required and not raw:
            errors[f.name] = f"{f.label}は必須です。"
            values[f.name] = None
            continue
        if f.max_length and len(raw) > f.max_length:
            errors[f.name] = f"{f.label}は{f.max_length}文字以内にしてください。"

        if f.kind == "date":
            if raw:
                try:
                    values[f.name] = date.fromisoformat(raw)
                except ValueError:
                    errors[f.name] = f"{f.label}は「2026-03-31」の形式で入力してください。"
                    values[f.name] = None
            else:
                values[f.name] = None
        elif f.kind == "decimal":
            if raw:
                try:
                    values[f.name] = _parse_decimal(raw)
                except InvalidOperation:
                    errors[f.name] = f"{f.label}は、0以上の数字（小数は2桁まで）で入力してください。"
                    values[f.name] = None
            else:
                values[f.name] = None
        elif f.kind == "select":
            options = dict(f.options()) if f.options else {}
            if raw and raw not in options:
                errors[f.name] = f"{f.label}の値が正しくありません。"
                values[f.name] = None
            else:
                values[f.name] = int(raw) if raw else None
        else:
            values[f.name] = raw or None

    order_text = _clean_text(form.get("display_order"))   # 空欄＝自動（追加時は最後の番号＋1、編集時は変更しない）
    shown_order = order_text
    order = None
    if order_text:
        try:
            order = int(order_text)
            if not 0 <= order <= 1_000_000:
                raise ValueError
        except ValueError:
            errors["display_order"] = "表示順は0以上の整数にしてください。"
            order = None

    values["display_order"] = order
    values["is_public"] = form.get("is_public") == "1"

    # 複数選択
    values["_multis"], shown_multis = {}, {}
    for m in spec.multis:
        valid = {v for v, _ in m.options()}
        picked = [v for v in form.getlist(m.name) if v in valid]
        shown_multis[m.name] = sorted(set(picked), key=int)
        values["_multis"][m.name] = [int(v) for v in shown_multis[m.name]]
        if m.required and not picked:
            errors[m.name] = f"{m.label.split('（')[0]}を、1つ以上選んでください。"

    # 子の行（共同研究者など）
    values["_children"], shown_children = {}, {}
    for cs in spec.children:
        rows, active, child_errors = _parse_children(cs, form)
        shown_children[cs.name] = rows
        values["_children"][cs.name] = active
        errors.update(child_errors)

    screen = {"fields": shown, "display_order": shown_order, "is_public": values["is_public"],
              "version": _clean_text(form.get("version")), "errors": errors,
              "multis": shown_multis, "children": shown_children}
    return values, screen, errors


def _parse_children(cs, form):
    errors = {}
    try:
        count = max(0, min(int(form.get(f"{cs.name}_count", "0")), 50))
    except ValueError:
        count = 0

    rows = []
    for i in range(count):
        prefix = f"{cs.name}_{i}"
        rows.append({
            "id": _clean_text(form.get(f"{prefix}_id")),
            "person_id": _clean_text(form.get(f"{prefix}_person")),
            "name": _clean_text(form.get(f"{prefix}_name")),
            "role": _clean_text(form.get(f"{prefix}_role")),
            "order": _clean_text(form.get(f"{prefix}_order")),
            "delete": form.get(f"{prefix}_delete") == "1",
        })

    active = []
    for i, row in enumerate(rows):
        key = f"{cs.name}_{i}"
        if row["delete"] or not (row["name"] or row["person_id"] or row["id"]):
            continue
        if not row["name"]:
            errors[key] = f"{cs.label}の{i + 1}行目：氏名が空です（削除する場合は「削除」にチェックしてください）。"
            continue
        if len(row["name"]) > cs.name_max:
            errors[key] = f"{cs.label}の{i + 1}行目：氏名は{cs.name_max}文字以内にしてください。"
            continue
        if len(row["role"]) > cs.role_max:
            errors[key] = f"{cs.label}の{i + 1}行目：{cs.role_label}は{cs.role_max}文字以内にしてください。"
            continue
        try:
            order = int(row["order"] or i + 1)
        except ValueError:
            errors[key] = f"{cs.label}の{i + 1}行目：順は整数にしてください。"
            continue
        person_id = None
        if row["person_id"]:
            if not row["person_id"].isdigit() or db.session.get(Person, int(row["person_id"])) is None:
                errors[key] = f"{cs.label}の{i + 1}行目：人物が見つかりません。画面を開き直してください。"
                continue
            person_id = int(row["person_id"])
        active.append({"id": int(row["id"]) if row["id"].isdigit() else None, "person_id": person_id,
                       "name": row["name"], "role": row["role"] or None, "order": order, "index": i})

    active.sort(key=lambda r: (r["order"], r["index"]))
    return rows, active, errors


def check_dates(spec, values):
    """日付の運用規則と、原表記との食い違いを調べる。注意の文章の一覧を返す（保存は止めない）。"""
    warnings = []
    for rule in spec.date_rules:
        value = values.get(rule.date_field)
        if value is None:
            continue
        edge = rule.edge(values) if callable(rule.edge) else rule.edge
        last = calendar.monthrange(value.year, value.month)[1]
        if edge == "start" and value.day != 1:
            warnings.append(f"{rule.label}（{value.isoformat()}）は月初日ではありません。開始・取得の日付は月初日（{value.year}-{value.month:02d}-01）にそろえる運用です。")
        if edge == "end" and value.day != last:
            warnings.append(f"{rule.label}（{value.isoformat()}）は月末日ではありません。終了の日付は月末日（{value.year}-{value.month:02d}-{last:02d}）にそろえる運用です。")
        if rule.display_field:
            parsed = parse_display_date(values.get(rule.display_field))
            if parsed and parsed[1] is not None and (value.year, value.month) != parsed:
                warnings.append(f"{rule.label}（{value.isoformat()}）と原表記（{values.get(rule.display_field)}）の年月が一致しません。")
    return warnings


# ------------------------------------------------------------------ 保存・監査

def _now():
    return datetime.now()


def snapshot(spec, record):
    data = {}
    for f in spec.fields:
        value = getattr(record, f.name)
        if isinstance(value, date):
            value = value.isoformat()
        elif isinstance(value, Decimal):
            value = str(value)
        data[f.name] = value
    data.update({
        "display_order": record.display_order, "is_public": record.is_public,
        "deleted_at": record.deleted_at.isoformat() if record.deleted_at else None,
    })
    for m in spec.multis:
        data[m.name] = linked_ids(spec, m, record)
    for cs in spec.children:
        data[cs.name] = [
            {"id": getattr(row, cs.pk), "person_id": row.person_id, "name": getattr(row, cs.name_field),
             "role": getattr(row, cs.role_field), "order": row.display_order}
            for row in child_rows(cs, record, spec)
        ]
    return data


def write_audit(spec, user, action, record_id, old, new):
    db.session.add(AuditLog(
        user_id=getattr(user, "user_id", None), action=action, table_name=spec.table,
        record_id=record_id,
        old_values=json.dumps(old, ensure_ascii=False, default=str) if old is not None else None,
        new_values=json.dumps(new, ensure_ascii=False, default=str) if new is not None else None,
        created_at=_now(),
    ))


def save(spec, record, values, researcher, user):
    """検証済みの値を保存する。新規なら record=None。保存した行を返す。"""
    created = record is None
    old = None if created else snapshot(spec, record)
    stamp = _now()

    if created:
        record = spec.model(researcher_id=researcher.researcher_id, created_at=stamp, updated_at=stamp,
                            display_order=0, is_public=0)
        db.session.add(record)

    for f in spec.fields:
        setattr(record, f.name, values[f.name])
    if values["display_order"] is not None:
        record.display_order = values["display_order"]
    elif created:
        record.display_order = _next_display_order(spec, record)
    record.is_public = 1 if values["is_public"] else 0
    record.updated_at = stamp

    db.session.flush()
    for m in spec.multis:
        _sync_multi(spec, m, record, values["_multis"][m.name])
    for cs in spec.children:
        _sync_children(spec, cs, record, values["_children"][cs.name], stamp)
    db.session.flush()
    write_audit(spec, user, "create" if created else "update", pk_value(spec, record), old, snapshot(spec, record))
    db.session.commit()
    return record


def _next_display_order(spec, record):
    """同じ表で、同じ研究者の、削除されていない記録の最後の番号＋1。"""
    model = spec.model
    last = db.session.execute(
        db.select(db.func.max(model.display_order)).where(
            model.researcher_id == record.researcher_id,
            model.deleted_at.is_(None), getattr(model, spec.pk) != pk_value(spec, record))
    ).scalar()
    return (last or 0) + 1


def _sync_multi(spec, m, record, wanted):
    """選択された分類に、リンクを揃える（外れたものは削除、増えたものは追加）。"""
    wanted = set(wanted)
    model = m.link_model
    have = set()
    for row in db.session.execute(
            db.select(model).where(getattr(model, m.self_key) == pk_value(spec, record))).scalars().all():
        other = getattr(row, m.other_key)
        if other in wanted:
            have.add(other)
        else:
            db.session.delete(row)
    for other in sorted(wanted - have):
        db.session.add(model(**{m.self_key: pk_value(spec, record), m.other_key: other}))


def _sync_children(spec, cs, record, rows, stamp):
    """子の行を揃える。既存の行は同じ番号のまま更新し、画面から外れた行は削除する。"""
    model = cs.model
    existing = {getattr(r, cs.pk): r for r in child_rows(cs, record, spec)}
    kept = set()

    for order, row in enumerate(rows, start=1):
        person_id = row["person_id"]
        if person_id is None:
            person = find_person(row["name"])
            if person is None:
                person = Person(name_ja=row["name"], created_at=stamp, updated_at=stamp)
                db.session.add(person)
                db.session.flush()
            person_id = person.person_id

        obj = existing.get(row["id"]) if row["id"] else None
        if obj is None:
            obj = model(**{cs.fk: pk_value(spec, record)})
            db.session.add(obj)
        else:
            kept.add(row["id"])
        setattr(obj, cs.name_field, row["name"])
        setattr(obj, cs.role_field, row["role"])
        obj.person_id = person_id
        obj.display_order = order

    for child_id, obj in existing.items():
        if child_id not in kept:
            db.session.delete(obj)


def set_public(spec, record, public, user):
    old = record.is_public
    record.is_public = 1 if public else 0
    record.updated_at = _now()
    write_audit(spec, user, "publish" if public else "unpublish", pk_value(spec, record),
                {"is_public": old}, {"is_public": record.is_public})
    db.session.commit()


def soft_delete(spec, record, user):
    stamp = _now()
    record.deleted_at = stamp
    record.updated_at = stamp
    write_audit(spec, user, "delete", pk_value(spec, record), {"deleted_at": None},
                {"deleted_at": stamp.isoformat()})
    db.session.commit()


def restore(spec, record, user):
    old = record.deleted_at.isoformat() if record.deleted_at else None
    record.deleted_at = None
    record.updated_at = _now()
    write_audit(spec, user, "restore", pk_value(spec, record), {"deleted_at": old}, {"deleted_at": None})
    db.session.commit()


def history(spec, record_id, limit=20):
    return db.session.execute(
        db.select(AuditLog)
        .where(AuditLog.table_name == spec.table, AuditLog.record_id == record_id)
        .order_by(AuditLog.created_at.desc(), AuditLog.log_id.desc())
        .limit(limit)
    ).scalars().all()

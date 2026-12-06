# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""研究者の基本情報と、履歴書用の個人情報（researcher_private）の編集。

validate() は、DBに触れない。画面の入力を検証し、保存できる形に直す。
"""
import datetime
import re
from collections import namedtuple

Field = namedtuple("Field", "name label kind max required help", defaults=(None, False, ""))

BASIC_FIELDS = [
    Field("name_ja", "氏名", "text", 100, True),
    Field("name_kana", "フリガナ", "text", 100),
    Field("name_en", "英字氏名", "text", 200),
    Field("affiliation", "所属", "text", 300, help="公開ページには、研究者の公開設定がオンのときだけ表示されます。"),
    Field("position", "職名", "text", 200),
    Field("research_field", "研究分野", "textarea", 2000),
    Field("research_keywords", "研究内容のキーワード", "textarea", 2000),
    Field("profile_text", "プロフィール文", "textarea", 5000),
    Field("profile_slug", "公開用の識別名", "slug", 50,
          help="英小文字・数字・ハイフン（3〜50字）。WordPress などで、この研究者の公開ページを指定するときに使います（例：kume-hiroshi）。"),
    Field("website_url", "ウェブサイト", "url", 1000),
    Field("researchmap_url", "researchmap", "url", 1000),
    Field("orcid", "ORCID", "text", 100),
]

PRIVATE_FIELDS = [
    Field("gender", "性別", "text", 20),
    Field("birth_date", "生年月日", "date", None),
    Field("nationality", "国籍", "text", 100, help="履歴書には、日本以外の場合だけ出力します。"),
    Field("address", "現住所", "textarea", 1000),
    Field("email_private", "E-mail", "email", 254),
    Field("phone_home", "電話（自宅）", "text", 50),
    Field("phone_mobile", "電話（携帯）", "text", 50),
    Field("nickname", "学内通称", "text", 100),
    Field("nickname_kana", "学内通称のフリガナ", "text", 100),
    Field("emergency_contact", "緊急連絡先", "textarea", 1000, help="氏名と電話番号。非常勤講師のみ必要です。"),
]

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,48}[a-z0-9]$")


def validate(form, today=None):
    """画面の入力（dict風）を検証する。戻り値: (clean, errors)。

    clean は、空欄を None にした値（birth_date は date、is_public は 0/1）。
    """
    today = today or datetime.date.today()
    clean, errors = {}, {}
    for f in BASIC_FIELDS + PRIVATE_FIELDS:
        raw = (form.get(f.name) or "").strip()
        if not raw:
            if f.required:
                errors[f.name] = f"{f.label}は必須です。"
            clean[f.name] = None
            continue
        if f.kind == "date":
            try:
                value = datetime.datetime.strptime(raw, "%Y-%m-%d").date()
            except ValueError:
                errors[f.name] = f"{f.label}は、年-月-日の形で入力してください。"
                clean[f.name] = None
                continue
            if value > today:
                errors[f.name] = f"{f.label}が未来の日付です。"
            clean[f.name] = value
            continue
        if f.max and len(raw) > f.max:
            errors[f.name] = f"{f.label}は{f.max}字までです。"
        if f.kind == "email" and not _EMAIL_RE.match(raw):
            errors[f.name] = f"{f.label}の形式が正しくありません。"
        if f.kind == "slug" and not _SLUG_RE.match(raw):
            errors[f.name] = f"{f.label}は、英小文字・数字・ハイフンの3〜50字にしてください。"
        if f.kind == "url" and not re.match(r"^https?://\S+$", raw):
            errors[f.name] = f"{f.label}は、http:// または https:// で始まるURLにしてください。"
        clean[f.name] = raw
    clean["is_public"] = 1 if form.get("is_public") else 0
    return clean, errors


def version_token(researcher, private):
    """更新競合の検出に使う印。画面を開いた後に、他で更新されていないかを調べる。"""
    def stamp(obj):
        value = getattr(obj, "updated_at", None) if obj is not None else None
        return value.isoformat() if value else ""
    return f"{stamp(researcher)}|{stamp(private)}"


def current_values(researcher, private):
    """画面に最初に表示する値（dict）。"""
    values = {f.name: getattr(researcher, f.name, None) for f in BASIC_FIELDS}
    values.update({f.name: getattr(private, f.name, None) if private is not None else None
                   for f in PRIVATE_FIELDS})
    values["is_public"] = getattr(researcher, "is_public", 0)
    return values


def apply(researcher, private, clean, now=None):
    """検証済みの値を、研究者と個人情報に書き込む。戻り値: (private, 変更した項目名の一覧)。

    private が None のときは、新しく作る。コミットは、呼び出し側で行う。
    """
    from app.models.private import ResearcherPrivate

    now = now or datetime.datetime.now()
    changed = []
    for f in BASIC_FIELDS:
        if getattr(researcher, f.name) != clean[f.name]:
            setattr(researcher, f.name, clean[f.name])
            changed.append(f.name)
    if int(researcher.is_public or 0) != clean["is_public"]:
        researcher.is_public = clean["is_public"]
        changed.append("is_public")
    if changed:
        researcher.updated_at = now

    new_private = private is None
    if new_private:
        private = ResearcherPrivate(researcher_id=researcher.researcher_id, created_at=now, updated_at=now)
    private_changed = []
    for f in PRIVATE_FIELDS:
        if getattr(private, f.name) != clean[f.name]:
            setattr(private, f.name, clean[f.name])
            private_changed.append(f.name)
    if private_changed:
        private.updated_at = now
    return private, changed + private_changed

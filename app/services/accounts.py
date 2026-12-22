# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""利用者（アカウント）の管理。

1アカウント＝1研究者。管理者が利用者を追加すると、その利用者専用の研究者情報も作られる。
利用者を停止しても、研究者のデータは削除しない（仕様書 4.5）。
パスワードは、監査ログにも残さない。
"""
import datetime
import json
import re

from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db
from app.models import AdminUser, AuditLog, Researcher

MIN_PASSWORD_LENGTH = 12
ROLE_EDITOR = "editor"
ROLE_ADMIN = "admin"
_USERNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,49}$")


def _now():
    return datetime.datetime.now()


def check_password_rules(password, username=None):
    """問題があれば、その説明を返す。なければ None。"""
    if len(password or "") < MIN_PASSWORD_LENGTH:
        return f"パスワードは{MIN_PASSWORD_LENGTH}文字以上にしてください。"
    if username and password.lower() == username.lower():
        return "パスワードに、ユーザー名と同じ文字列は使えません。"
    return None


def validate_new_user(form):
    """新規利用者の入力を検証する。戻り値: (clean, errors)。"""
    username = (form.get("username") or "").strip()
    display_name = (form.get("display_name") or "").strip()
    password = form.get("password") or ""
    confirm = form.get("password_confirm") or ""
    errors = {}

    if not _USERNAME_RE.match(username):
        errors["username"] = "ユーザー名は、英数字と . _ - の3〜50字（先頭は英数字）にしてください。"
    elif db.session.execute(db.select(AdminUser.user_id).where(AdminUser.username == username)).first():
        errors["username"] = "このユーザー名は、すでに使われています。"
    if not display_name:
        errors["display_name"] = "氏名は必須です。"
    elif len(display_name) > 100:
        errors["display_name"] = "氏名は100字までです。"
    problem = check_password_rules(password, username)
    if problem:
        errors["password"] = problem
    elif password != confirm:
        errors["password_confirm"] = "確認用のパスワードが一致しません。"
    return {"username": username, "display_name": display_name, "password": password}, errors


def _audit(admin_user, action, table, record_id, new_values=None):
    db.session.add(AuditLog(
        user_id=getattr(admin_user, "user_id", None), action=action, table_name=table,
        record_id=record_id,
        new_values=json.dumps(new_values, ensure_ascii=False) if new_values is not None else None,
        created_at=_now(),
    ))


def create_user(clean, admin_user):
    """利用者と、その専用の研究者情報を作る。最初のログイン後に、パスワードの変更を求める。"""
    now = _now()
    researcher = Researcher(name_ja=clean["display_name"], is_active=1, is_public=0,
                            created_at=now, updated_at=now)
    db.session.add(researcher)
    db.session.flush()
    user = AdminUser(
        username=clean["username"], display_name=clean["display_name"],
        password_hash=generate_password_hash(clean["password"]),
        role=ROLE_EDITOR, is_active=1, researcher_id=researcher.researcher_id,
        must_change_password=1, created_at=now, updated_at=now,
    )
    db.session.add(user)
    db.session.flush()
    _audit(admin_user, "create", "admin_users", user.user_id,
           {"username": user.username, "researcher_id": researcher.researcher_id})
    db.session.commit()
    return user


def set_active(user, active, admin_user):
    """利用者の停止・再開。問題があれば、その説明を返す。研究者のデータには触れない。"""
    if not active:
        if user.user_id == getattr(admin_user, "user_id", None):
            return "自分自身のアカウントは、停止できません。"
        if user.role == ROLE_ADMIN:
            others = db.session.execute(
                db.select(db.func.count()).select_from(AdminUser).where(
                    AdminUser.role == ROLE_ADMIN, AdminUser.is_active == 1,
                    AdminUser.user_id != user.user_id)
            ).scalar_one()
            if others == 0:
                return "有効な管理者が、いなくなります。停止できません。"
    user.is_active = 1 if active else 0
    user.updated_at = _now()
    _audit(admin_user, "update", "admin_users", user.user_id, {"is_active": user.is_active})
    db.session.commit()
    return None


def reset_password(user, new_password, confirm, admin_user):
    """管理者による、パスワードの再設定。最初のログイン後に、変更を求める。説明（誤り）か None を返す。"""
    problem = check_password_rules(new_password, user.username)
    if problem:
        return problem
    if new_password != confirm:
        return "確認用のパスワードが一致しません。"
    user.password_hash = generate_password_hash(new_password)
    user.must_change_password = 1
    user.updated_at = _now()
    _audit(admin_user, "update", "admin_users", user.user_id, {"password": "reset"})
    db.session.commit()
    return None


def change_own_password(user, current, new_password, confirm):
    """本人によるパスワードの変更。誤りの説明（項目名→説明）を返す。なければ空。"""
    errors = {}
    if not check_password_hash(user.password_hash, current or ""):
        errors["current"] = "現在のパスワードが正しくありません。"
    problem = check_password_rules(new_password, user.username)
    if problem:
        errors["new"] = problem
    elif check_password_hash(user.password_hash, new_password):
        errors["new"] = "現在と同じパスワードは、使えません。"
    elif new_password != confirm:
        errors["confirm"] = "確認用のパスワードが一致しません。"
    if errors:
        return errors
    user.password_hash = generate_password_hash(new_password)
    user.must_change_password = 0
    user.updated_at = _now()
    _audit(user, "update", "admin_users", user.user_id, {"password": "changed"})
    db.session.commit()
    return {}


def list_users():
    """利用者の一覧（研究者名つき）。"""
    rows = db.session.execute(
        db.select(AdminUser, Researcher.name_ja, Researcher.profile_slug)
        .outerjoin(Researcher, Researcher.researcher_id == AdminUser.researcher_id)
        .order_by(AdminUser.user_id)
    ).all()
    return [{"user": u, "researcher_name": name, "slug": slug} for u, name, slug in rows]

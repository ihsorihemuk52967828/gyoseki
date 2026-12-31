# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""復旧用の符号：パスワードの再設定と、符号の発行（個人利用モードのみ）。"""
import datetime

from flask import Blueprint, make_response, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import select
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db
from app.models import AdminUser
from app.services import recovery as svc

bp = Blueprint("recovery", __name__)
MIN_PASSWORD_LENGTH = 12


def code_page(code, next_url):
    """符号を表示する画面（この1回だけ。保存・キャッシュさせない）。"""
    response = make_response(render_template("auth/recovery_code.html", code=code, next_url=next_url))
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.route("/recover", methods=["GET", "POST"])
def recover():
    errors, username = [], ""
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        wait = svc.locked_seconds()
        if wait:
            errors.append(f"続けて失敗したため、しばらく操作できません（あと約{wait // 60 + 1}分）。")
        else:
            code = request.form.get("code", "")
            pw1 = request.form.get("password", "")
            pw2 = request.form.get("password2", "")
            user = db.session.scalar(select(AdminUser).where(AdminUser.username == username))
            if user is not None and user.is_active and user.recovery_code_hash:
                valid = svc.check_code(user.recovery_code_hash, code)
            else:
                svc.check_code(svc.DUMMY_HASH, code)
                valid = False

            if not valid:
                svc.record_failure()
                errors.append("ユーザー名または復旧用の符号が違います。")
            elif len(pw1) < MIN_PASSWORD_LENGTH:
                errors.append(f"新しいパスワードは{MIN_PASSWORD_LENGTH}文字以上にしてください。")
            elif pw1 == username:
                errors.append("ユーザー名と同じパスワードは使えません。")
            elif pw1 != pw2:
                errors.append("新しいパスワードが一致しません。")
            else:
                new_code = svc.new_code()
                user.password_hash = generate_password_hash(pw1)
                user.must_change_password = 0
                user.recovery_code_hash = svc.hash_code(new_code)
                user.updated_at = datetime.datetime.now()
                db.session.commit()
                svc.reset_failures()
                return code_page(new_code, url_for("auth.login"))
    return render_template("auth/recover.html", errors=errors, username=username)


@bp.route("/account/recovery", methods=["GET", "POST"])
@login_required
def manage():
    error = None
    user = current_user._get_current_object()
    if request.method == "POST":
        if not check_password_hash(user.password_hash, request.form.get("password", "")):
            error = "現在のパスワードが違います。"
        else:
            code = svc.new_code()
            user.recovery_code_hash = svc.hash_code(code)
            user.updated_at = datetime.datetime.now()
            db.session.commit()
            return code_page(code, url_for("recovery.manage"))
    return render_template("main/recovery.html", has_code=bool(user.recovery_code_hash), error=error)

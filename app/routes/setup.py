# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""初回起動の初期設定画面。管理者が1人もいない間だけ使える。"""
import re

from flask import Blueprint, current_app, redirect, render_template_string, request, url_for
from sqlalchemy import func, select
from werkzeug.security import generate_password_hash

from app.extensions import db
from app.models import AdminUser, Researcher
from app.routes.recovery import code_page
from app.services import recovery as recovery_svc

bp = Blueprint("setup", __name__)

USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]{3,50}$")
MIN_PASSWORD_LENGTH = 12

PAGE = """<!doctype html>
<html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>初期設定</title>
<style>
body{font-family:-apple-system,"Hiragino Sans",sans-serif;max-width:32rem;margin:3rem auto;padding:0 1rem;line-height:1.7}
label{display:block;margin-top:1rem;font-weight:bold}
input{width:100%;padding:.5rem;font-size:1rem;box-sizing:border-box}
button{margin-top:1.5rem;padding:.6rem 1.5rem;font-size:1rem}
.err{background:#fde8e8;border:1px solid #e0a0a0;padding:.5rem 1rem;margin-top:1rem}
small{color:#555;font-weight:normal}
</style></head><body>
<h1>初期設定</h1>
<p>ようこそ。最初に、あなたの氏名と、ログイン用の情報を登録します。
データは、このパソコンの中にだけ保存されます。</p>
{% if errors %}<div class="err">{% for e in errors %}<div>{{ e }}</div>{% endfor %}</div>{% endif %}
<form method="post">
<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
<label>氏名 <small>（例：山田 太郎）</small>
<input name="name" value="{{ values.name }}" required autofocus></label>
<label>ログイン用のユーザー名 <small>（英数字と . _ - の3〜50字）</small>
<input name="username" value="{{ values.username }}" required autocapitalize="off"></label>
<label>パスワード <small>（12文字以上）</small>
<input type="password" name="password" required></label>
<label>パスワード（確認）
<input type="password" name="password2" required></label>
<button type="submit">登録して始める</button>
</form></body></html>"""


def has_admin():
    if current_app.config.get("_SETUP_DONE"):
        return True
    found = bool(db.session.scalar(select(func.count()).select_from(AdminUser)))
    if found:
        current_app.config["_SETUP_DONE"] = True
    return found


@bp.route("/setup", methods=["GET", "POST"])
def setup():
    if has_admin():
        return redirect(url_for("auth.login"))

    errors, values = [], {"name": "", "username": ""}
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        username = request.form.get("username", "").strip()
        pw1 = request.form.get("password", "")
        pw2 = request.form.get("password2", "")
        values = {"name": name, "username": username}

        if not name:
            errors.append("氏名を入力してください。")
        elif len(name) > 100:
            errors.append("氏名は100文字以内にしてください。")
        if not USERNAME_RE.match(username):
            errors.append("ユーザー名は、英数字と . _ - の3〜50字にしてください。")
        if len(pw1) < MIN_PASSWORD_LENGTH:
            errors.append(f"パスワードは{MIN_PASSWORD_LENGTH}文字以上にしてください。")
        elif pw1 == username:
            errors.append("ユーザー名と同じパスワードは使えません。")
        elif pw1 != pw2:
            errors.append("パスワードが一致しません。")

        if not errors:
            researcher = Researcher(name_ja=name)
            db.session.add(researcher)
            db.session.flush()
            code = recovery_svc.new_code()
            db.session.add(AdminUser(
                username=username, display_name=name,
                password_hash=generate_password_hash(pw1),
                role="admin", is_active=1,
                researcher_id=researcher.researcher_id, must_change_password=0,
                recovery_code_hash=recovery_svc.hash_code(code),
            ))
            db.session.commit()
            current_app.config["_SETUP_DONE"] = True
            return code_page(code, url_for("auth.login"))

    return render_template_string(PAGE, errors=errors, values=values)

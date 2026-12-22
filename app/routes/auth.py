# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
from flask import (
    render_template,
    redirect,
    url_for,
    request,
    session,
    flash,
)
import time
from flask_login import login_user, logout_user, current_user
from werkzeug.security import check_password_hash

from app.extensions import db
from app.models import AdminUser
from app.routes import auth_bp


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.index"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        user = db.session.execute(
            db.select(AdminUser).where(
                AdminUser.username == username
            )
        ).scalar_one_or_none()

        if (
            user is None
            or not user.is_active
            or not check_password_hash(user.password_hash, password)
        ):
            flash("ユーザー名またはパスワードが正しくありません。", "error")
            return render_template("auth/login.html"), 401

        login_user(user, remember=False)
        session["last_activity_at"] = time.time()

        next_url = request.args.get("next")

        if next_url and next_url.startswith("/") and not next_url.startswith("//"):
            return redirect(next_url)

        return redirect(url_for("main.index"))

    return render_template("auth/login.html")


@auth_bp.route("/logout", methods=["POST"])
def logout():
    if current_user.is_authenticated:
        logout_user()
        flash("ログアウトしました。", "success")

    return redirect(url_for("auth.login"))


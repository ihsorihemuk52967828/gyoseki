# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""パスワードの変更（本人）と、利用者の管理（管理者）。

管理者ができるのは、利用者の追加・停止・再開・パスワードの再設定だけである。
他の利用者の業績・記録・個人情報は、管理者でも見られない（data は研究者ごとに分離している）。
"""
from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.access import ROLE_ADMIN, ROLE_EDITOR, role_required
from app.extensions import db
from app.models import AdminUser
from app.routes import main_bp
from app.services import accounts as svc

any_user = role_required(ROLE_EDITOR, ROLE_ADMIN)
admin_only = role_required(ROLE_ADMIN)


# ------------------------------------------------------------------ 本人のパスワード変更

@main_bp.route("/account/password", methods=["GET", "POST"])
@any_user
def account_password():
    errors = {}
    if request.method == "POST":
        errors = svc.change_own_password(
            current_user, request.form.get("current"), request.form.get("new"), request.form.get("confirm"))
        if not errors:
            flash("パスワードを変更しました。", "success")
            return redirect(url_for("main.index"))
    status = 400 if errors else 200
    return render_template(
        "main/account_password.html", errors=errors, forced=bool(current_user.must_change_password),
    ), status


# ------------------------------------------------------------------ 利用者の管理（管理者）

@main_bp.get("/admin/users")
@admin_only
def admin_users():
    return render_template("main/admin_users.html", users=svc.list_users(), me=current_user.user_id)


@main_bp.route("/admin/users/new", methods=["GET", "POST"])
@admin_only
def admin_user_new():
    form, errors = {}, {}
    if request.method == "POST":
        clean, errors = svc.validate_new_user(request.form)
        form = {"username": clean["username"], "display_name": clean["display_name"]}
        if not errors:
            svc.create_user(clean, current_user)
            flash(f"利用者「{clean['display_name']}」を追加しました。初期パスワードを、本人にお伝えください"
                  "（最初のログイン後に、変更が求められます）。", "success")
            return redirect(url_for("main.admin_users"))
    return render_template("main/admin_user_new.html", form=form, errors=errors), (400 if errors else 200)


def _target(user_id):
    user = db.session.get(AdminUser, user_id)
    if user is None:
        abort(404)
    return user


@main_bp.post("/admin/users/<int:user_id>/active")
@admin_only
def admin_user_active(user_id):
    user = _target(user_id)
    active = request.form.get("value") == "1"
    problem = svc.set_active(user, active, current_user)
    if problem:
        flash(problem, "error")
    else:
        flash("再開しました。" if active else "停止しました（データは、そのまま残ります）。", "success")
    return redirect(url_for("main.admin_users"))


@main_bp.route("/admin/users/<int:user_id>/password", methods=["GET", "POST"])
@admin_only
def admin_user_password(user_id):
    user = _target(user_id)
    error = None
    if request.method == "POST":
        error = svc.reset_password(user, request.form.get("new"), request.form.get("confirm"), current_user)
        if not error:
            flash("パスワードを再設定しました。本人にお伝えください（最初のログイン後に、変更が求められます）。", "success")
            return redirect(url_for("main.admin_users"))
    return render_template("main/admin_user_password.html", target=user, error=error), (400 if error else 200)

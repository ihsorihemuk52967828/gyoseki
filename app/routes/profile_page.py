# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""研究者の基本情報と、履歴書用の個人情報の編集画面（/profile）。

個人情報（生年月日・住所・電話・E-mail など）は、監査ログに値を残さず、
変更した項目名だけを記録する。
"""
import datetime
import json

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.access import ROLE_ADMIN, ROLE_EDITOR, role_required
from app.extensions import db
from app.models.admin import AuditLog
from app.models.private import ResearcherPrivate
from app.routes import main_bp
from app.services import profile_edit as svc
from app.models import Researcher
from app.services.current import current_researcher

allowed = role_required(ROLE_EDITOR, ROLE_ADMIN)


def _render(researcher, private, values, errors, status=200):
    def build(fields):
        return [{
            "name": f.name, "label": f.label, "kind": f.kind, "max": f.max, "required": f.required,
            "help": f.help, "error": errors.get(f.name),
            "value": ("" if values.get(f.name) is None else values.get(f.name)),
        } for f in fields]

    return render_template(
        "main/profile.html",
        basic=build(svc.BASIC_FIELDS), private=build(svc.PRIVATE_FIELDS),
        is_public=bool(values.get("is_public")), errors=errors,
        version=svc.version_token(researcher, private),
    ), status


@main_bp.route("/profile", methods=["GET", "POST"])
@allowed
def profile_edit():
    researcher = current_researcher()
    if researcher is None:
        abort(404)
    private = db.session.get(ResearcherPrivate, researcher.researcher_id)

    if request.method == "GET":
        return _render(researcher, private, svc.current_values(researcher, private), {})

    # 画面を開いた後に、他で更新されていないか
    if request.form.get("version") != svc.version_token(researcher, private):
        flash("画面を開いた後に、別の操作で更新されました。開き直して、やり直してください。", "error")
        return _render(researcher, private, svc.current_values(researcher, private), {}, status=409)

    clean, errors = svc.validate(request.form)
    slug = clean.get("profile_slug")
    if slug and "profile_slug" not in errors:
        taken = db.session.execute(
            db.select(Researcher.researcher_id).where(
                Researcher.profile_slug == slug, Researcher.researcher_id != researcher.researcher_id)
        ).first()
        if taken:
            errors["profile_slug"] = "この識別名は、すでに使われています。"
    if errors:
        values = dict(request.form)
        values["is_public"] = clean["is_public"]
        return _render(researcher, private, values, errors, status=400)

    private, changed = svc.apply(researcher, private, clean)
    if changed:
        db.session.add(private)
        db.session.add(AuditLog(
            user_id=current_user.user_id, action="update", table_name="researchers",
            record_id=researcher.researcher_id,
            new_values=json.dumps({"changed": changed}, ensure_ascii=False),
            created_at=datetime.datetime.now(),
        ))
        db.session.commit()
        flash("保存しました。", "success")
    else:
        flash("変更はありません。", "success")
    return redirect(url_for("main.profile_edit"))

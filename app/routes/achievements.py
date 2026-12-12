# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""業績の一覧・詳細・追加・編集・公開切り替え・削除と復元（管理画面）。"""
from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.access import ROLE_ADMIN, ROLE_EDITOR, role_required
from app.extensions import db
from app.models import Achievement, Researcher
from app.routes import main_bp
from app.services import achievement_edit as edit
from app.services import admin_list
from app.services import publications as svc
from app.services.current import owned_or_404, require_researcher
from app.services.wareki import parse_display_date

MAX_KEYWORD_LENGTH = 100
NEW_ROWS = 5      # 新規追加で最初に用意する著者欄の数
EXTRA_ROWS = 3    # 既存の業績の編集で、追加用に用意する著者欄の数
ADD_ROWS = 3      # 「行を追加」で増やす数

allowed = role_required(ROLE_EDITOR, ROLE_ADMIN)


def _get_achievement(achievement_id):
    """自分の研究者の業績だけを返す。他の人の業績は、存在しないものとして扱う（404）。"""
    return owned_or_404(db.session.get(Achievement, achievement_id))


def _researcher_for_new():
    return require_researcher()


def _blank_author(order=""):
    return {"person_id": "", "name": "", "contribution": "", "order": order, "delete": False}


def _pad(authors, count):
    return authors + [_blank_author() for _ in range(count)]


def _render_form(form, *, mode, achievement=None, status=200):
    catalog = svc.type_catalog()
    parsed = parse_display_date(form["fields"].get("date_display"))
    return render_template(
        "main/achievement_form.html",
        form=form, mode=mode, achievement=achievement, catalog=catalog, parsed=parsed,
    ), status


# ------------------------------------------------------------------ 一覧

@main_bp.get("/achievements")
@allowed
def achievements():
    catalog = svc.type_catalog()
    codes = {code for code, _ in catalog}

    type_code = svc.normalize_type(request.args.get("type", "").strip() or None)
    if type_code not in codes:
        type_code = None

    public = request.args.get("public")
    if public not in ("0", "1"):
        public = None

    keyword = request.args.get("q", "").strip()[:MAX_KEYWORD_LENGTH] or None
    order = "asc" if request.args.get("order") == "asc" else "desc"
    deleted = request.args.get("deleted") == "1"

    researcher = require_researcher()
    rows = admin_list.list_achievements(
        type_code=type_code, public=public, keyword=keyword, order=order, deleted=deleted,
        researcher_id=researcher.researcher_id,
    )

    return render_template(
        "main/achievements.html",
        rows=rows, total=admin_list.count_all(researcher.researcher_id), catalog=catalog, deleted=deleted,
        filters={"type_code": type_code, "public": public, "keyword": keyword, "order": order},
    )


# ------------------------------------------------------------------ 詳細

@main_bp.get("/achievements/<int:achievement_id>")
@allowed
def achievement_detail(achievement_id):
    achievement = _get_achievement(achievement_id)
    researcher = db.session.get(Researcher, achievement.researcher_id)

    item = svc.to_public_dict(achievement, researcher)
    catalog = svc.type_catalog()
    labels = dict(catalog)
    groups = [{"code": item["type"], "name": labels.get(item["type"], item["type"]), "items": [item]}]

    return render_template(
        "main/achievement_detail.html",
        achievement=achievement, item=item, groups=groups, with_style=True,
        type_label=labels.get(item["type"], achievement.achievement_type),
        parsed=parse_display_date(achievement.date_display),
        history=edit.history(achievement_id),
    )


# ------------------------------------------------------------------ 追加

@main_bp.route("/achievements/new", methods=["GET", "POST"])
@allowed
def achievement_new():
    researcher = _researcher_for_new()

    if request.method == "GET":
        form = edit.blank_form()
        form["authors"] = _pad([], NEW_ROWS)
        return _render_form(form, mode="new")

    values, form, errors = edit.parse_form(request.form)
    if request.form.get("add_rows"):
        form["errors"] = {}
        form["authors"] = _pad(form["authors"], ADD_ROWS)
        return _render_form(form, mode="new")
    if errors:
        flash("入力に誤りがあります。内容を確認してください。", "error")
        return _render_form(form, mode="new", status=422)

    saved = edit.save(None, values, form["authors"], researcher, current_user)
    flash("追加しました。", "success")
    return redirect(url_for("main.achievement_detail", achievement_id=saved.achievement_id))


# ------------------------------------------------------------------ 編集

@main_bp.route("/achievements/<int:achievement_id>/edit", methods=["GET", "POST"])
@allowed
def achievement_edit(achievement_id):
    achievement = _get_achievement(achievement_id)
    if achievement.deleted_at is not None:
        flash("削除済みの業績は編集できません。先に復元してください。", "warning")
        return redirect(url_for("main.achievement_detail", achievement_id=achievement_id))

    if request.method == "GET":
        form = edit.form_from_achievement(achievement)
        form["authors"] = _pad(form["authors"], EXTRA_ROWS)
        return _render_form(form, mode="edit", achievement=achievement)

    values, form, errors = edit.parse_form(request.form)
    if request.form.get("add_rows"):
        form["errors"] = {}
        form["authors"] = _pad(form["authors"], ADD_ROWS)
        return _render_form(form, mode="edit", achievement=achievement)

    if form["version"] != edit.version_of(achievement):
        flash("この業績は、開いたあとに更新されています。内容を確認して、開き直してください。", "error")
        return _render_form(form, mode="edit", achievement=achievement, status=409)
    if errors:
        flash("入力に誤りがあります。内容を確認してください。", "error")
        return _render_form(form, mode="edit", achievement=achievement, status=422)

    edit.save(achievement, values, form["authors"], None, current_user)
    flash("保存しました。", "success")
    return redirect(url_for("main.achievement_detail", achievement_id=achievement_id))


# ------------------------------------------------------------------ 公開・削除・復元

@main_bp.post("/achievements/<int:achievement_id>/public")
@allowed
def achievement_public(achievement_id):
    achievement = _get_achievement(achievement_id)
    if achievement.deleted_at is not None:
        abort(400)
    public = request.form.get("value") == "1"
    edit.set_public(achievement, public, current_user)
    flash("公開にしました。" if public else "非公開にしました。", "success")
    return redirect(request.form.get("next") if _safe_next(request.form.get("next"))
                    else url_for("main.achievement_detail", achievement_id=achievement_id))


@main_bp.post("/achievements/<int:achievement_id>/delete")
@allowed
def achievement_delete(achievement_id):
    achievement = _get_achievement(achievement_id)
    if achievement.deleted_at is None:
        edit.soft_delete(achievement, current_user)
        flash("削除しました（「削除済み」の一覧から復元できます）。", "success")
    return redirect(url_for("main.achievements"))


@main_bp.post("/achievements/<int:achievement_id>/restore")
@allowed
def achievement_restore(achievement_id):
    achievement = _get_achievement(achievement_id)
    if achievement.deleted_at is not None:
        edit.restore(achievement, current_user)
        flash("復元しました。", "success")
    return redirect(url_for("main.achievement_detail", achievement_id=achievement_id))


def _safe_next(target):
    """同じサイト内の相対パスだけを許す。"""
    return bool(target) and target.startswith("/") and not target.startswith("//") and "\\" not in target

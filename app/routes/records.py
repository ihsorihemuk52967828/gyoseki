# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""その他の記録（経歴・学歴・資格・学会・担当授業・社会貢献・教育活動・研究助成）の管理画面。

表ごとの違いは app/services/records.py の RecordSpec にまとめ、ここは共通の処理だけを持つ。
"""
from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.access import ROLE_ADMIN, ROLE_EDITOR, role_required
from app.extensions import db
from app.routes import main_bp
from app.services import publications as svc
from app.services import records as rec
from app.services.current import owned_or_404, require_researcher

allowed = role_required(ROLE_EDITOR, ROLE_ADMIN)
MAX_KEYWORD_LENGTH = 100
NEW_ROWS = 3      # 追加画面で最初に用意する、子の行（共同研究者など）の数
EXTRA_ROWS = 2    # 編集画面で、追加用に用意する空の行の数
ADD_ROWS = 3      # 「行を追加」で増やす数


def _spec(slug):
    spec = rec.get_spec(slug)
    if spec is None:
        abort(404)
    return spec


def _record(spec, record_id):
    """自分の研究者の記録だけを返す。他の人の記録は、存在しないものとして扱う（404）。"""
    return owned_or_404(db.session.get(spec.model, record_id))


def _safe_next(target):
    return bool(target) and target.startswith("/") and not target.startswith("//") and "\\" not in target


def _render_form(spec, form, *, mode, record=None, status=200):
    options = {f.name: f.options() for f in spec.fields if f.kind == "select" and f.options}
    multi_options = {m.name: m.options() for m in spec.multis}
    history = rec.history(spec, rec.pk_value(spec, record)) if record is not None else []
    return render_template(
        "records/form.html", spec=spec, form=form, mode=mode, record=record,
        record_id=rec.pk_value(spec, record) if record is not None else None,
        options=options, multi_options=multi_options, history=history,
    ), status


# ------------------------------------------------------------------ 一覧

@main_bp.get("/records")
@allowed
def records_index():
    researcher = require_researcher()
    items = [(spec, rec.count_all(spec, researcher.researcher_id)) for spec in rec.SPECS.values()]
    return render_template("records/index.html", items=items)


@main_bp.get("/records/<slug>")
@allowed
def records_list(slug):
    spec = _spec(slug)
    public = request.args.get("public")
    if public not in ("0", "1"):
        public = None
    keyword = request.args.get("q", "").strip()[:MAX_KEYWORD_LENGTH] or None
    deleted = request.args.get("deleted") == "1"

    researcher = require_researcher()
    rows = rec.list_rows(spec, keyword=keyword, public=public, deleted=deleted,
                         researcher_id=researcher.researcher_id)
    return render_template(
        "records/list.html", spec=spec, rows=rows, total=rec.count_all(spec, researcher.researcher_id),
        deleted=deleted,
        filters={"public": public, "keyword": keyword},
        pk=lambda row: rec.pk_value(spec, row),
    )


# ------------------------------------------------------------------ 追加

@main_bp.route("/records/<slug>/new", methods=["GET", "POST"])
@allowed
def records_new(slug):
    spec = _spec(slug)
    researcher = require_researcher()

    if request.method == "GET":
        return _render_form(spec, rec.pad_children(rec.blank_form(spec), NEW_ROWS), mode="new")

    values, form, errors = rec.parse_form(spec, request.form)
    if request.form.get("add_rows"):           # 行の追加：保存せずに、空の行を足して再表示する
        form["errors"] = {}
        return _render_form(spec, rec.pad_children(form, ADD_ROWS), mode="new")
    if errors:
        flash("入力に誤りがあります。内容を確認してください。", "error")
        return _render_form(spec, form, mode="new", status=422)

    warnings = rec.check_dates(spec, values)
    saved = rec.save(spec, None, values, researcher, current_user)
    flash("追加しました。", "success")
    for message in warnings:
        flash("注意：" + message, "warning")
    return redirect(url_for("main.records_edit", slug=slug, record_id=rec.pk_value(spec, saved)))


# ------------------------------------------------------------------ 編集

@main_bp.route("/records/<slug>/<int:record_id>/edit", methods=["GET", "POST"])
@allowed
def records_edit(slug, record_id):
    spec = _spec(slug)
    record = _record(spec, record_id)

    if record.deleted_at is not None and request.method == "POST":
        abort(400)

    if request.method == "GET":
        form = rec.pad_children(rec.form_from_record(spec, record), EXTRA_ROWS)
        return _render_form(spec, form, mode="edit", record=record)

    values, form, errors = rec.parse_form(spec, request.form)
    if request.form.get("add_rows"):
        form["errors"] = {}
        return _render_form(spec, rec.pad_children(form, ADD_ROWS), mode="edit", record=record)
    if form["version"] != rec.version_of(record):
        flash("この記録は、開いたあとに更新されています。内容を確認して、開き直してください。", "error")
        return _render_form(spec, form, mode="edit", record=record, status=409)
    if errors:
        flash("入力に誤りがあります。内容を確認してください。", "error")
        return _render_form(spec, form, mode="edit", record=record, status=422)

    warnings = rec.check_dates(spec, values)
    rec.save(spec, record, values, None, current_user)
    flash("保存しました。", "success")
    for message in warnings:
        flash("注意：" + message, "warning")
    return redirect(url_for("main.records_edit", slug=slug, record_id=record_id))


# ------------------------------------------------------------------ 公開・削除・復元

@main_bp.post("/records/<slug>/<int:record_id>/public")
@allowed
def records_public(slug, record_id):
    spec = _spec(slug)
    record = _record(spec, record_id)
    if record.deleted_at is not None:
        abort(400)
    public = request.form.get("value") == "1"
    rec.set_public(spec, record, public, current_user)
    flash("公開にしました。" if public else "非公開にしました。", "success")
    target = request.form.get("next")
    return redirect(target if _safe_next(target) else url_for("main.records_edit", slug=slug, record_id=record_id))


@main_bp.post("/records/<slug>/<int:record_id>/delete")
@allowed
def records_delete(slug, record_id):
    spec = _spec(slug)
    record = _record(spec, record_id)
    if record.deleted_at is None:
        rec.soft_delete(spec, record, current_user)
        flash("削除しました（「削除済み」の一覧から復元できます）。", "success")
    return redirect(url_for("main.records_list", slug=slug))


@main_bp.post("/records/<slug>/<int:record_id>/restore")
@allowed
def records_restore(slug, record_id):
    spec = _spec(slug)
    record = _record(spec, record_id)
    if record.deleted_at is not None:
        rec.restore(spec, record, current_user)
        flash("復元しました。", "success")
    return redirect(url_for("main.records_edit", slug=slug, record_id=record_id))

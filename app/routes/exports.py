# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""Excel出力（教育研究業績書・履歴書）を、画面からダウンロードする。

出力は公開設定に依存しない（論理削除されていない全件）。履歴書には個人情報が含まれるため、
ログインしている利用者だけが実行でき、実行したことを監査ログに残す。
性別・健康状態・学内通称は、画面で入力し、保存しない（監査ログにも残さない）。
"""
import datetime
import io
import json

from flask import abort, render_template, request, send_file
from flask_login import current_user

from app.access import ROLE_ADMIN, ROLE_EDITOR, role_required
from app.extensions import db
from app.models.admin import AuditLog
from app.routes import main_bp
from app.services import export_gyosekisho, export_rirekisho
from app.services.current import current_researcher

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
ERAS = {"wareki": "和暦", "seireki": "西暦"}

allowed = role_required(ROLE_EDITOR, ROLE_ADMIN)


def _researcher():
    researcher = current_researcher()
    if researcher is None:
        abort(404)
    return researcher


def _era():
    era = request.form.get("era", "")
    if era not in ERAS:
        abort(400)
    return era


def _text(name, limit):
    value = (request.form.get(name) or "").strip()
    if len(value) > limit:
        abort(400)
    return value or None


def _log(kind, researcher_id, era):
    db.session.add(AuditLog(
        user_id=current_user.user_id,
        action="export",
        table_name=f"export:{kind}",
        record_id=researcher_id,
        new_values=json.dumps({"era": era}, ensure_ascii=False),
        created_at=datetime.datetime.now(),
    ))
    db.session.commit()


def _send(workbook, filename):
    buffer = io.BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    return send_file(buffer, mimetype=XLSX, as_attachment=True, download_name=filename)


@main_bp.get("/exports")
@allowed
def exports_index():
    return render_template("main/exports.html", eras=ERAS)


@main_bp.post("/exports/gyosekisho")
@allowed
def exports_gyosekisho():
    era = _era()
    researcher = _researcher()
    data = export_gyosekisho.collect_data(researcher.researcher_id)
    workbook = export_gyosekisho.build_workbook(data, labels=data.get("labels"), era=era)
    _log("gyosekisho", researcher.researcher_id, era)
    return _send(workbook, f"教育研究業績書_{datetime.date.today():%Y%m%d}.xlsx")


@main_bp.post("/exports/rirekisho")
@allowed
def exports_rirekisho():
    era = _era()
    researcher = _researcher()
    data = export_rirekisho.collect_data(
        researcher.researcher_id,
        gender=_text("gender", 20),
        health=_text("health", 500),
        nickname=_text("nickname", 100),
    )
    workbook = export_rirekisho.build_workbook(data, era=era)
    _log("rirekisho", researcher.researcher_id, era)
    return _send(workbook, f"履歴書_{datetime.date.today():%Y%m%d}.xlsx")

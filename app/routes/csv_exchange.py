# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""業績のCSV入出力（取り込みはプレビュー→確定の2段階）。"""
import io
import secrets
import tempfile
from datetime import datetime
from pathlib import Path

from flask import abort, current_app, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user

from app.access import ROLE_ADMIN, ROLE_EDITOR, role_required
from app.extensions import db
from app.routes import main_bp
from app.services import backup as backup_svc
from app.services import csv_io as svc
from app.services import csv_records as rsvc
from app.services import json_io as jsvc
from app.services import records as rec_svc
from app.services import researchmap_io as rmsvc
from app.services.current import require_researcher

allowed = role_required(ROLE_EDITOR, ROLE_ADMIN)
CSV_MIME = "text/csv; charset=utf-8"


def _work_dir():
    home = current_app.config.get("HOME_DIR")
    return Path(home) if home else Path(tempfile.gettempdir())


def _stash_path(token):
    return _work_dir() / f"csv-upload-{token}.csv"


@main_bp.get("/achievements/csv")
@allowed
def csv_index():
    require_researcher()
    return render_template("main/csv_io.html")


@main_bp.get("/achievements/csv/template")
@allowed
def csv_template():
    require_researcher()
    return send_file(io.BytesIO(svc.template_csv().encode("utf-8-sig")),
                     mimetype=CSV_MIME, as_attachment=True,
                     download_name="achievements-template.csv")


@main_bp.get("/achievements/csv/export")
@allowed
def csv_export():
    researcher = require_researcher()
    text = svc.export_csv(researcher)
    return send_file(io.BytesIO(text.encode("utf-8-sig")),
                     mimetype=CSV_MIME, as_attachment=True,
                     download_name=f"achievements-{datetime.now():%Y-%m-%d}.csv")


@main_bp.post("/achievements/csv/preview")
@allowed
def csv_preview():
    researcher = require_researcher()
    upload = request.files.get("csv_file")
    if not upload or not upload.filename:
        flash("CSVファイルを選んでください。", "error")
        return redirect(url_for("main.csv_index"))
    try:
        text, _enc = svc.decode(upload.read())
    except ValueError as e:
        flash(str(e), "error")
        return redirect(url_for("main.csv_index"))

    token = secrets.token_hex(8)
    path = _stash_path(token)
    path.write_text(text, encoding="utf-8")
    report = svc.parse(text, researcher)
    if report["fatal"]:
        path.unlink(missing_ok=True)
        flash(report["fatal"], "error")
        return redirect(url_for("main.csv_index"))
    return render_template("main/csv_io_preview.html", report=report, token=token)


@main_bp.post("/achievements/csv/execute")
@allowed
def csv_execute():
    researcher = require_researcher()
    token = request.form.get("token", "")
    if not token.isalnum():
        abort(400)
    path = _stash_path(token)
    if not path.exists():
        flash("取り込みの確認が切れました。もう一度、ファイルを選んでください。", "error")
        return redirect(url_for("main.csv_index"))

    text = path.read_text(encoding="utf-8")
    report = svc.parse(text, researcher)
    include = request.form.get("include_duplicates") == "1"
    _safety_backup()
    result = svc.commit(report, researcher, current_user, include_duplicates=include)
    path.unlink(missing_ok=True)
    flash(f"取り込みました：{result['imported']}件"
          f"（重複で飛ばしたもの {result['skipped_duplicates']}件、"
          f"エラーの行 {result['skipped_errors']}件）。", "success")
    return redirect(url_for("main.achievements"))


# ------------------------------------------------------------------ 記録系

def _record_spec(slug):
    spec = rec_svc.get_spec(slug)
    if spec is None:
        abort(404)
    return spec


def _record_stash_path(slug, token):
    return _work_dir() / f"csv-records-{slug}-{token}.csv"


@main_bp.get("/records/csv")
@allowed
def records_csv_index():
    require_researcher()
    return render_template("main/csv_records.html", specs=list(rec_svc.SPECS.values()))


@main_bp.get("/records/csv/<slug>/template")
@allowed
def records_csv_template(slug):
    require_researcher()
    spec = _record_spec(slug)
    return send_file(io.BytesIO(rsvc.template_csv(spec).encode("utf-8-sig")),
                     mimetype=CSV_MIME, as_attachment=True,
                     download_name=f"{slug}-template.csv")


@main_bp.get("/records/csv/<slug>/export")
@allowed
def records_csv_export(slug):
    researcher = require_researcher()
    spec = _record_spec(slug)
    text = rsvc.export_csv(spec, researcher)
    return send_file(io.BytesIO(text.encode("utf-8-sig")),
                     mimetype=CSV_MIME, as_attachment=True,
                     download_name=f"{slug}-{datetime.now():%Y-%m-%d}.csv")


@main_bp.post("/records/csv/preview")
@allowed
def records_csv_preview():
    researcher = require_researcher()
    spec = _record_spec(request.form.get("slug", ""))
    upload = request.files.get("csv_file")
    if not upload or not upload.filename:
        flash("CSVファイルを選んでください。", "error")
        return redirect(url_for("main.records_csv_index"))
    try:
        text, _enc = svc.decode(upload.read())
    except ValueError as e:
        flash(str(e), "error")
        return redirect(url_for("main.records_csv_index"))

    token = secrets.token_hex(8)
    path = _record_stash_path(spec.slug, token)
    path.write_text(text, encoding="utf-8")
    report = rsvc.parse(spec, text, researcher)
    if report["fatal"]:
        path.unlink(missing_ok=True)
        flash(report["fatal"], "error")
        return redirect(url_for("main.records_csv_index"))
    return render_template("main/csv_records_preview.html", report=report, token=token, spec=spec)


@main_bp.post("/records/csv/execute")
@allowed
def records_csv_execute():
    researcher = require_researcher()
    spec = _record_spec(request.form.get("slug", ""))
    token = request.form.get("token", "")
    if not token.isalnum():
        abort(400)
    path = _record_stash_path(spec.slug, token)
    if not path.exists():
        flash("取り込みの確認が切れました。もう一度、ファイルを選んでください。", "error")
        return redirect(url_for("main.records_csv_index"))

    text = path.read_text(encoding="utf-8")
    report = rsvc.parse(spec, text, researcher)
    include = request.form.get("include_duplicates") == "1"
    _safety_backup()
    result = rsvc.commit(report, spec, researcher, current_user, include_duplicates=include)
    path.unlink(missing_ok=True)
    flash(f"{spec.title}を取り込みました：{result['imported']}件"
          f"（重複で飛ばしたもの {result['skipped_duplicates']}件、"
          f"エラーの行 {result['skipped_errors']}件）。", "success")
    return redirect(url_for("main.records_list", slug=spec.slug))


# ------------------------------------------------------------------ JSON

def _json_stash_path(token):
    return _work_dir() / f"json-upload-{token}.json"


@main_bp.get("/json")
@allowed
def json_index():
    require_researcher()
    return render_template("main/json_io.html")


@main_bp.get("/json/export")
@allowed
def json_export():
    researcher = require_researcher()
    text = jsvc.export_json(researcher)
    return send_file(io.BytesIO(text.encode("utf-8")),
                     mimetype="application/json", as_attachment=True,
                     download_name=f"gyoseki-{datetime.now():%Y-%m-%d}.json")


@main_bp.post("/json/preview")
@allowed
def json_preview():
    researcher = require_researcher()
    upload = request.files.get("json_file")
    if not upload or not upload.filename:
        flash("JSONファイルを選んでください。", "error")
        return redirect(url_for("main.json_index"))
    try:
        text, _enc = svc.decode(upload.read())
    except ValueError as e:
        flash(str(e), "error")
        return redirect(url_for("main.json_index"))

    token = secrets.token_hex(8)
    path = _json_stash_path(token)
    path.write_text(text, encoding="utf-8")
    report = jsvc.parse(text, researcher)
    if report["fatal"]:
        path.unlink(missing_ok=True)
        flash(report["fatal"], "error")
        return redirect(url_for("main.json_index"))
    return render_template("main/json_preview.html", report=report, token=token)


@main_bp.post("/json/execute")
@allowed
def json_execute():
    researcher = require_researcher()
    token = request.form.get("token", "")
    if not token.isalnum():
        abort(400)
    path = _json_stash_path(token)
    if not path.exists():
        flash("取り込みの確認が切れました。もう一度、ファイルを選んでください。", "error")
        return redirect(url_for("main.json_index"))

    text = path.read_text(encoding="utf-8")
    report = jsvc.parse(text, researcher)
    include = request.form.get("include_duplicates") == "1"
    _safety_backup()
    result = jsvc.commit(report, researcher, current_user, include_duplicates=include)
    path.unlink(missing_ok=True)
    flash(f"JSONから取り込みました：{result['imported']}件"
          f"（重複で飛ばしたもの {result['skipped_duplicates']}件、"
          f"エラーの項目 {result['skipped_errors']}件）。", "success")
    return redirect(url_for("main.json_index"))


# ------------------------------------------------------------------ researchmap

def _rm_stash_path(token):
    return _work_dir() / f"researchmap-upload-{token}.json"


@main_bp.get("/researchmap")
@allowed
def researchmap_index():
    require_researcher()
    return render_template("main/researchmap_io.html")


@main_bp.get("/researchmap/export")
@allowed
def researchmap_export():
    researcher = require_researcher()
    text, notes = rmsvc.export_jsonl(researcher)
    for note in notes:
        flash(note)
    return send_file(io.BytesIO(text.encode("utf-8")),
                     mimetype="application/json", as_attachment=True,
                     download_name=f"researchmap-{datetime.now():%Y-%m-%d}.jsonl")


@main_bp.post("/researchmap/preview")
@allowed
def researchmap_preview():
    researcher = require_researcher()
    upload = request.files.get("json_file")
    if not upload or not upload.filename:
        flash("researchmapのJSONファイルを選んでください。", "error")
        return redirect(url_for("main.researchmap_index"))
    try:
        text, _enc = svc.decode(upload.read())
    except ValueError as e:
        flash(str(e), "error")
        return redirect(url_for("main.researchmap_index"))

    token = secrets.token_hex(8)
    path = _rm_stash_path(token)
    path.write_text(text, encoding="utf-8")
    report = rmsvc.parse(text, researcher)
    if report["fatal"]:
        path.unlink(missing_ok=True)
        flash(report["fatal"], "error")
        return redirect(url_for("main.researchmap_index"))
    return render_template("main/researchmap_preview.html", report=report, token=token)


@main_bp.post("/researchmap/execute")
@allowed
def researchmap_execute():
    researcher = require_researcher()
    token = request.form.get("token", "")
    if not token.isalnum():
        abort(400)
    path = _rm_stash_path(token)
    if not path.exists():
        flash("取り込みの確認が切れました。もう一度、ファイルを選んでください。", "error")
        return redirect(url_for("main.researchmap_index"))

    text = path.read_text(encoding="utf-8")
    report = rmsvc.parse(text, researcher)
    include = request.form.get("include_duplicates") == "1"
    _safety_backup()
    result = rmsvc.commit(report, researcher, current_user, include_duplicates=include)
    path.unlink(missing_ok=True)
    flash(f"researchmapから取り込みました：{result['imported']}件"
          f"（重複で飛ばしたもの {result['skipped_duplicates']}件、"
          f"エラーの項目 {result['skipped_errors']}件、"
          f"未対応の種別 {result['skipped_unsupported']}件）。", "success")
    return redirect(url_for("main.achievements"))


def _safety_backup():
    """個人利用モード（SQLiteファイル）では、取り込み直前の状態を自動バックアップに残す。"""
    if not current_app.config.get("STANDALONE"):
        return
    url = db.engine.url.database
    if not url or url == ":memory:":
        return
    home = Path(current_app.config["HOME_DIR"])
    bak = home / f"data.sqlite.bak-{datetime.now():%Y%m%d-%H%M%S}"
    backup_svc._copy_db(Path(url), bak)
    backup_svc.prune(home)

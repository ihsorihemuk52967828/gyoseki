# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""バックアップと復元の画面（個人利用モードの管理者のみ）。"""
from datetime import datetime
from pathlib import Path

from flask import abort, current_app, flash, redirect, render_template, request, send_file, session, url_for
from flask_login import current_user, login_required, logout_user

from app.extensions import db
from app.routes import main_bp
from app.services import backup as svc


def _require_admin():
    if not current_app.config.get("STANDALONE"):
        abort(404)
    if current_user.role != "admin":
        abort(403)


def _db_path():
    path = db.engine.url.database
    if not path or path == ":memory:":
        abort(404)
    return Path(path)


@main_bp.get("/backup")
@login_required
def backup_index():
    _require_admin()
    autos = [{"name": p.name, "size": p.stat().st_size,
              "time": datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y年%m月%d日 %H:%M")}
             for p in svc.auto_backups(current_app.config["HOME_DIR"])]
    return render_template("main/backup.html", autos=autos, home=current_app.config["HOME_DIR"])


@main_bp.post("/backup/download")
@login_required
def backup_download():
    _require_admin()
    from app import bootstrap
    buf = svc.make_backup_zip(_db_path(), bootstrap.SCHEMA_VERSION)
    return send_file(buf, mimetype="application/zip", as_attachment=True,
                     download_name=f"research-profile-{datetime.now():%Y-%m-%d}.zip")


@main_bp.post("/backup/restore")
@login_required
def backup_restore():
    _require_admin()
    from app import bootstrap
    upload = request.files.get("backup_file")
    if not upload or not upload.filename:
        flash("復元するファイルを選んでください。", "error")
        return redirect(url_for("main.backup_index"))

    home = Path(current_app.config["HOME_DIR"])
    db_path = _db_path()
    tmp_zip = home / "upload.restoring.zip"
    upload.save(tmp_zip)
    try:
        staged, _bak = svc.restore(tmp_zip, db_path, home, bootstrap.SCHEMA_VERSION)
    except svc.RestoreError as e:
        flash(f"復元できませんでした：{e}現在のデータは変わっていません。", "error")
        return redirect(url_for("main.backup_index"))
    finally:
        tmp_zip.unlink(missing_ok=True)

    db.session.remove()
    db.engine.dispose()
    svc.swap(staged, db_path)
    svc.prune(home)
    bootstrap.initialize()          # 古いバックアップで足りない表があれば補う
    logout_user()
    session.clear()
    flash("復元しました。ログインし直してください。", "success")
    return redirect(url_for("auth.login"))

# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
import ipaddress
import os
import threading
import time

from flask import Flask, abort, flash, jsonify, redirect, request, session, url_for
from flask_login import current_user, logout_user
from sqlalchemy import text

from app.config import Config
from app.extensions import db, login_manager, csrf
from app.models import AdminUser
from app.routes import auth_bp, main_bp, public_bp
from app.routes import auth as auth_routes
from app.routes import main as main_routes
from app.routes import achievements as achievement_routes  # noqa: F401  業績の編集ルートの登録
from app.routes import records as record_routes  # noqa: F401  その他の記録のルートの登録
from app.routes import public as public_routes  # noqa: F401  公開用ルートの登録
from app.routes import accounts as account_routes  # noqa: F401  パスワード変更・利用者管理のルートの登録
from app.routes import csv_exchange as csv_routes  # noqa: F401  CSV入出力のルートの登録


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    from app.version import VERSION

    @app.context_processor
    def inject_version():
        return {"app_version": VERSION}

    db.init_app(app)

    if app.config.get("PUBLIC_ONLY"):
        # 公開専用では、ログイン・CSRFの仕組みを初期化しない。
        # Flask-Login は初期化するとテンプレート描画のたびにユーザーを読み込もうとし、
        # user_loader が未登録だと例外になる（公開ページが500になる）ため。
        _setup_public_only(app)
        return app

    login_manager.init_app(app)
    csrf.init_app(app)

    if not app.config.get("STANDALONE"):
        # サーバー運用（MariaDB版）で許可リストが設定されていれば、接続元を絞る。
        # 未設定のときは制限しない（Docker試用や開発の従来どおり）。
        networks = _parse_networks(app.config.get("ALLOWED_CLIENT_IPS") or [])
        if networks:
            @app.before_request
            def restrict_clients():
                if not _ip_allowed(request.remote_addr, networks):
                    abort(403)

    if app.config.get("STANDALONE"):
        # 手元のPCだけで完結する個人利用モード：初回起動でDBを自動で整える
        from app import bootstrap
        from app.routes.setup import bp as setup_bp, has_admin
        from app.routes.recovery import bp as recovery_bp

        with app.app_context():
            bootstrap.initialize()
        app.register_blueprint(setup_bp)
        app.register_blueprint(recovery_bp)

        @app.get("/healthz")
        def healthz_standalone():
            return jsonify({"status": "ok", "app": "gyoseki"})

        # 新しい版の確認（個人利用モードだけ。サーバー運用では問い合わせない）
        from app.update_check import UpdateChecker
        update_checker = UpdateChecker(app.config["HOME_DIR"])
        app.extensions["update_checker"] = update_checker
        if not app.config.get("TESTING"):
            update_checker.start()

        @app.get("/update-check")
        def update_check_status():
            if not current_user.is_authenticated:
                abort(403)
            return jsonify(update_checker.status())

        @app.post("/update-check/settings")
        def update_check_settings():
            if not current_user.is_authenticated:
                abort(403)
            data = request.get_json(silent=True) or {}
            if data.get("action") == "check":
                return jsonify({"ok": True, **update_checker.check_now()})
            ok = update_checker.apply_action(data.get("action"),
                                             data.get("version"))
            return jsonify({"ok": ok, **update_checker.status()})

        @app.post("/quit")
        def standalone_quit():
            """アプリを終了する（このPCからの操作だけ受け付ける）。"""
            if request.remote_addr not in ("127.0.0.1", "::1"):
                abort(403)
            port_file = app.config["HOME_DIR"] / "port.json"

            def stop():
                time.sleep(0.5)          # 「終了しました」の画面を返し終えてから止める
                port_file.unlink(missing_ok=True)
                os._exit(0)

            threading.Thread(target=stop, daemon=True).start()
            return (
                '<!doctype html><html lang="ja"><head><meta charset="utf-8"><title>終了しました</title></head>'
                '<body style="font-family:-apple-system,sans-serif;max-width:32rem;margin:4rem auto;line-height:1.8">'
                "<h1>終了しました</h1><p>このタブは閉じて構いません。</p>"
                "<p>もう一度使うときは、アプリのアイコンをダブルクリックしてください。</p></body></html>"
            )

        @app.after_request
        def add_quit_button(response):
            if (response.mimetype != "text/html" or response.direct_passthrough
                    or request.endpoint == "standalone_quit"):
                return response
            body = response.get_data(as_text=True)
            if "</body>" not in body:
                return response
            from flask_wtf.csrf import generate_csrf
            button = (
                '<form method="post" action="/quit" '
                'onsubmit="return confirm(\'終了しますか？（入力したデータは保存されています）\')" '
                'style="position:fixed;right:12px;bottom:12px;margin:0;z-index:9999">'
                f'<input type="hidden" name="csrf_token" value="{generate_csrf()}">'
                '<button type="submit" style="padding:.4rem .9rem;font-size:.9rem;'
                'border:1px solid #999;border-radius:6px;background:#fff;color:#333;cursor:pointer">終了</button>'
                "</form>"
            )
            response.set_data(body.replace("</body>", button + "</body>", 1))
            return response

        @app.before_request
        def require_first_run_setup():
            if request.endpoint in ("setup.setup", "static", "healthz_standalone", "standalone_quit") or has_admin():
                return None
            return redirect(url_for("setup.setup"))

    login_manager.login_view = "auth.login"
    login_manager.login_message = "ログインしてください。"
    login_manager.login_message_category = "warning"

    @app.before_request
    def enforce_session_idle_timeout():
        if not current_user.is_authenticated:
            return None

        now = time.time()
        last_activity = session.get("last_activity_at")
        timeout = app.config["SESSION_IDLE_TIMEOUT_SECONDS"]

        if not isinstance(last_activity, (int, float)) or now - last_activity >= timeout:
            logout_user()
            session.clear()
            flash("一定時間操作がなかったため、ログアウトしました。", "warning")
            return redirect(url_for("auth.login", next=request.path))

        session["last_activity_at"] = now

    @app.before_request
    def enforce_password_change():
        """初期パスワードのままの利用者は、パスワードを変更するまで、ほかの画面を使えない。"""
        if not current_user.is_authenticated or not getattr(current_user, "must_change_password", 0):
            return None
        if request.endpoint in ("main.account_password", "auth.logout", "static"):
            return None
        return redirect(url_for("main.account_password"))

    @login_manager.user_loader
    def load_user(user_id):
        try:
            admin_id = int(user_id)
        except (TypeError, ValueError):
            return None

        user = db.session.get(AdminUser, admin_id)

        if user is None or not user.is_active:
            return None

        return user

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(public_bp)

    @app.get("/healthz")
    def healthz():
        return jsonify({"status": "ok", "app": "gyoseki"})

    @app.get("/health/db")
    def database_health():
        if db.engine.dialect.name == "sqlite":
            import sqlite3
            return jsonify({"database": "sqlite", "user": "-",
                            "version": sqlite3.sqlite_version, "status": "connected"})
        result = db.session.execute(
            text("SELECT DATABASE(), CURRENT_USER(), VERSION()")
        ).one()

        return jsonify({
            "database": result[0],
            "user": result[1],
            "version": result[2],
            "status": "connected",
        })

    return app


def _parse_networks(entries):
    return [ipaddress.ip_network(entry, strict=False) for entry in entries]


def _ip_allowed(remote_addr, networks):
    try:
        address = ipaddress.ip_address(remote_addr)
    except ValueError:
        return False
    address = getattr(address, "ipv4_mapped", None) or address
    return any(address in network for network in networks)


def _setup_public_only(app):
    """公開専用モード：公開3パスだけを登録し、許可したクライアントIPに限定する。"""
    networks = _parse_networks(app.config.get("PUBLIC_ALLOWED_CLIENT_IPS", []))

    if not networks:
        # 許可リストが空のまま全公開になる事故を避ける（起動時に止める）
        raise RuntimeError("PUBLIC_ALLOWED_CLIENT_IPS が空です。.env を確認してください。")

    @app.before_request
    def restrict_clients():
        if not _ip_allowed(request.remote_addr, networks):
            abort(403)

    @app.get("/healthz")
    def healthz():
        return jsonify({"status": "ok"})

    app.register_blueprint(public_bp)

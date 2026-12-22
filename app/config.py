# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
import os
import secrets
import shutil
import sys
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL


load_dotenv()


def _standalone():
    """DB接続の設定（DATABASE_URL か DB_NAME）がなければ、手元で完結する個人利用モード。"""
    return not (os.getenv("DATABASE_URL") or os.getenv("DB_NAME"))


def _migrate_home(old, new):
    """旧バージョンの保存先（Documents/ResearchProfile）を、新しい保存先へ複製する。

    元のフォルダは残す（退避として機能する）。port.json（旧プロセスの記録）は持ち込まない。
    """
    try:
        shutil.copytree(old, new, ignore=shutil.ignore_patterns("port.json"))
    except FileExistsError:
        return
    print(f"保存先を移行しました：{old} → {new}（元のフォルダは残してあります）", file=sys.stderr)


def _home_dir():
    # GYOSEKI_HOME が現在の指定。RESEARCH_PROFILE_HOME は、旧バージョンとの互換のため読む。
    env = os.getenv("GYOSEKI_HOME") or os.getenv("RESEARCH_PROFILE_HOME")
    if env:
        return Path(env)
    if sys.platform == "win32":
        # Windowsでは %LOCALAPPDATA%\Gyoseki。書類フォルダがOneDriveへ
        # リダイレクトされている場合に、SQLiteが同期対象になる事態を避ける。
        local = os.getenv("LOCALAPPDATA")
        if local:
            return Path(local) / "Gyoseki"
        return Path.home() / "AppData" / "Local" / "Gyoseki"
    if sys.platform.startswith("linux"):
        # Linuxでは XDG_DATA_HOME（既定 ~/.local/share）/Gyoseki
        data_home = os.getenv("XDG_DATA_HOME")
        base = Path(data_home) if data_home else Path.home() / ".local" / "share"
        return base / "Gyoseki"
    new = Path.home() / "Documents" / "Gyoseki"
    old = Path.home() / "Documents" / "ResearchProfile"
    if not new.exists() and old.exists():
        _migrate_home(old, new)
    return new


def _local_secret_key():
    """秘密鍵を、保存先に初回だけ作る（本人以外は読めない権限）。"""
    home = _home_dir()
    home.mkdir(parents=True, exist_ok=True)
    path = home / "secret_key"
    if not path.exists():
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_hex(32))
    return path.read_text().strip()


class Config:
    STANDALONE = _standalone()
    HOME_DIR = _home_dir()
    SECRET_KEY = os.getenv("FLASK_SECRET_KEY") or (_local_secret_key() if STANDALONE else None)

    if not SECRET_KEY:
        raise RuntimeError(
            "FLASK_SECRET_KEY が設定されていません。"
            ".env を確認してください。"
        )

    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL") or (
        # as_posix()でWindowsの C:\... を C:/... にそろえる
        f"sqlite:///{(HOME_DIR / 'data.sqlite').as_posix()}" if STANDALONE else None
    ) or URL.create(
        drivername="mysql+pymysql",
        username=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3306")),
        database=os.getenv("DB_NAME"),
        query={"charset": "utf8mb4"},
    )

    # ブラウザから公開APIを直接呼ぶ外部サイトのオリジン（カンマ区切り）。
    # WordPressがサーバー側で取得する構成なら空のままでよい。
    PUBLIC_API_ALLOWED_ORIGINS = [
        origin.strip()
        for origin in os.getenv("PUBLIC_API_ALLOWED_ORIGINS", "").split(",")
        if origin.strip()
    ]

    # サーバー運用（MariaDB版）で、管理画面への接続を許可する元（カンマ区切り、CIDR可）。
    # 空のままでは制限しない。導入スクリプトが、待ち受けるLANアドレスに合わせて設定する。
    ALLOWED_CLIENT_IPS = [
        entry.strip()
        for entry in os.getenv("GYOSEKI_ALLOWED_CLIENT_IPS", "").split(",")
        if entry.strip()
    ]

    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
    }

    # セッションCookieのセキュリティ設定
    SESSION_COOKIE_HTTPONLY = True
    # 同じPCで、別のアプリ（ポートだけが違う）が動いていても、ログインが混ざらないようにする
    SESSION_COOKIE_NAME = "gyoseki_session" if STANDALONE else "session"
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "0" if STANDALONE else "1") != "0"
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_PERMANENT = False
    SESSION_IDLE_TIMEOUT_SECONDS = 1800


def _csv(value):
    return [item.strip() for item in value.split(",") if item.strip()]


class PublicConfig(Config):
    """公開専用サービス（run_public.py）の設定。

    管理画面・ログイン・/health/db は登録せず、公開3パスだけを提供する。
    許可したクライアントIP（またはCIDR）以外からの接続は403で拒否する。
    """

    PUBLIC_ONLY = True
    PUBLIC_ALLOWED_CLIENT_IPS = _csv(
        os.getenv("PUBLIC_ALLOWED_CLIENT_IPS", "127.0.0.1")
    )

# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""新しいPythonプロセスで、公開専用アプリが実際に動くかを確かめる。

単体テストは同じプロセス内で何度もアプリを作るため、Flask-Loginなどの
モジュール単位の状態が前のテストから残り、起動直後にしか起きない不具合を
見逃すことがある。本ファイルは、他のテストから切り離して実行する。

実行: python -m tests.fresh_process_check   （終了コード0なら正常）
"""
import os
import sys

os.environ.setdefault("FLASK_SECRET_KEY", "test-secret-key")
os.environ.setdefault("DB_USER", "test")
os.environ.setdefault("DB_NAME", "test")

from sqlalchemy.pool import StaticPool

from app import create_app
from app.config import PublicConfig
from app.extensions import db
from app.models import Achievement, AchievementDetail, Researcher
from tests.test_public import NOW, _strip_mysql_defaults  # MySQL型のSQLite対応も読み込む


class FreshConfig(PublicConfig):
    TESTING = False   # 例外を握りつぶさず、本番と同じく500として返す
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_ENGINE_OPTIONS = {
        "poolclass": StaticPool,
        "connect_args": {"check_same_thread": False},
    }
    PUBLIC_ALLOWED_CLIENT_IPS = ["192.0.2.21"]


def main():
    app = create_app(FreshConfig)
    with app.app_context():
        _strip_mysql_defaults()
        db.create_all()
        researcher = Researcher(name_ja="山田 太郎", is_active=1, is_public=1,
                                created_at=NOW, updated_at=NOW)
        db.session.add(researcher)
        db.session.flush()
        achievement = Achievement(
            researcher_id=researcher.researcher_id, achievement_type="PAPER",
            title="公開論文", date_display="平成12年4月", is_public=1,
            display_order=0, created_at=NOW, updated_at=NOW,
        )
        db.session.add(achievement)
        db.session.flush()
        db.session.add(AchievementDetail(achievement_id=achievement.achievement_id))
        db.session.commit()

    client = app.test_client()
    failed = False
    for url in ("/healthz", "/publications", "/embed/publications", "/api/v1/publications"):
        response = client.get(url, environ_base={"REMOTE_ADDR": "192.0.2.21"})
        print(f"{url:24} {response.status_code}")
        failed = failed or response.status_code != 200
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()

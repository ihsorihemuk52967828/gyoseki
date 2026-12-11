# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""MariaDB 版（サーバー運用）の起動（waitress）。

管理画面を含む本体を、.env の接続先データベースで動かす。
導入は tools/install_server.py が行い、常駐は OS の仕組み（macOS は
LaunchAgent、Linux は systemd）に登録する。

.env の設定:
  GYOSEKI_BIND_HOST=192.168.1.10        # 待ち受けるアドレス（既定は127.0.0.1）
  GYOSEKI_BIND_PORT=5050
  GYOSEKI_ALLOWED_CLIENT_IPS=192.168.1.10,192.168.1.21   # 接続を許可する元（任意、CIDR可）
"""
import os

from waitress import serve

from app import create_app

app = create_app()


if __name__ == "__main__":
    serve(
        app,
        host=os.getenv("GYOSEKI_BIND_HOST", "127.0.0.1"),
        port=int(os.getenv("GYOSEKI_BIND_PORT", "5050")),
        threads=4,
    )

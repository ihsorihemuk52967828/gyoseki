# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""公開専用サービスの起動（waitress）。

管理画面は含まれない。公開3パス（/publications, /api/v1/publications,
/embed/publications）と /healthz だけを提供する。

.env の設定:
  PUBLIC_BIND_HOST=127.0.0.1          # 待ち受けるLANアドレス（既定は127.0.0.1）
  PUBLIC_BIND_PORT=5001
  PUBLIC_ALLOWED_CLIENT_IPS=127.0.0.1   # 接続を許可する元（カンマ区切り、CIDR可）
"""
import os

from waitress import serve

from app import create_app
from app.config import PublicConfig

app = create_app(PublicConfig)


if __name__ == "__main__":
    serve(
        app,
        host=os.getenv("PUBLIC_BIND_HOST", "127.0.0.1"),
        port=int(os.getenv("PUBLIC_BIND_PORT", "5001")),
        threads=4,
    )

# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし

import os

# 開発者の .env（MariaDB版の接続先、接続元の制限など）が、テストの結果を左右しないようにする。
# app.config は、読み込みの時点で環境変数を決めるため、app を読み込む前に、ここで整える。
os.environ["PYTHON_DOTENV_DISABLED"] = "1"
os.environ.setdefault("FLASK_SECRET_KEY", "test")
for _name in list(os.environ):
    if _name.startswith(("GYOSEKI_BIND_", "GYOSEKI_ALLOWED_", "PUBLIC_")):
        del os.environ[_name]

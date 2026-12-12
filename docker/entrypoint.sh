#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
# 初回だけ秘密鍵を作り、/data（ホスト側の data/app）に保存する
set -e
mkdir -p /data
if [ ! -s /data/secret_key ]; then
  python -c "import secrets; print(secrets.token_hex(32))" > /data/secret_key
  chmod 600 /data/secret_key
fi
export FLASK_SECRET_KEY="$(cat /data/secret_key)"
exec "$@"

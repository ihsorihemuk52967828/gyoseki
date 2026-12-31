#!/bin/sh
# Gyoseki（MariaDB 版）の導入・更新の入口。本体は tools/install_server.py。
set -e
cd "$(dirname "$0")/.."
exec python3 tools/install_server.py "$@"

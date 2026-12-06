#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
# 試用版のセットアップ（macOS、Homebrew の MariaDB 前提）
#   1. データベースとアプリ用ユーザーを作る（パスワードは自動生成）
#   2. .env を作る（秘密鍵を自動生成）
#   3. 構造（db/schema.sql）とマスター（db/master.sql）、指定された試用データを読み込む
#
# 使い方（プロジェクトのディレクトリで）:
#   ./setup_trial.sh ../research-profile-data/data.sql
# 名前を変えたい場合:
#   DB=別の名前 DBUSER=別の名前 ./setup_trial.sh <データのSQL>
#
# 安全のため、同じ名前のDB・ユーザー・.env がすでにある場合は、何もせずに中止する。

set -euo pipefail
cd "$(dirname "$0")"

DB="${DB:-research_profile}"
DBUSER="${DBUSER:-research_profile_app}"
DATA_SQL="${1:-}"

die() { echo "中止: $*" >&2; exit 1; }

[[ "$DB" =~ ^[A-Za-z0-9_]+$ ]]     || die "DB の名前は、英数字と _ だけにしてください"
[[ "$DBUSER" =~ ^[A-Za-z0-9_]+$ ]] || die "DBUSER の名前は、英数字と _ だけにしてください"

command -v mariadb >/dev/null || die "mariadb コマンドがありません（brew install mariadb）"
command -v python3 >/dev/null || die "python3 がありません"
[ -f db/schema.sql ] && [ -f db/master.sql ] \
  || die "db/schema.sql または db/master.sql がありません（プロジェクトのディレクトリで実行してください）"
[ ! -e .env ] || die ".env がすでにあります（上書きしません）"
if [ -n "$DATA_SQL" ] && [ ! -f "$DATA_SQL" ]; then die "$DATA_SQL が見つかりません"; fi

mariadb -N -e "SELECT 1" >/dev/null 2>&1 \
  || die "MariaDB に接続できません（brew services start mariadb を実行してください）"

if [ -n "$(mariadb -N -e "SHOW DATABASES LIKE '$DB'")" ]; then
  die "データベース $DB はすでにあります。DB=別の名前 ./setup_trial.sh ... として実行してください"
fi
if [ "$(mariadb -N -e "SELECT COUNT(*) FROM mysql.user WHERE user='$DBUSER'")" != "0" ]; then
  die "ユーザー $DBUSER はすでにあります。DBUSER=別の名前 ./setup_trial.sh ... として実行してください"
fi

DBPW="$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')"
SECRET="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"

echo "データベース $DB とユーザー $DBUSER を作ります..."
mariadb -e "CREATE DATABASE \`$DB\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
mariadb -e "CREATE USER '$DBUSER'@'localhost' IDENTIFIED BY '$DBPW'; \
            CREATE USER '$DBUSER'@'127.0.0.1' IDENTIFIED BY '$DBPW'; \
            GRANT ALL ON \`$DB\`.* TO '$DBUSER'@'localhost'; \
            GRANT ALL ON \`$DB\`.* TO '$DBUSER'@'127.0.0.1'"

echo ".env を作ります..."
(
  umask 077
  cat > .env <<EOF
FLASK_SECRET_KEY=$SECRET
DB_HOST=127.0.0.1
DB_PORT=3306
DB_NAME=$DB
DB_USER=$DBUSER
DB_PASSWORD=$DBPW
SESSION_COOKIE_SECURE=1
EOF
)

echo "構造とマスターを読み込みます..."
mariadb "$DB" < db/schema.sql
mariadb "$DB" < db/master.sql

if [ -n "$DATA_SQL" ]; then
  echo "試用データ（${DATA_SQL}）を読み込みます..."
  mariadb "$DB" < "$DATA_SQL"
fi

COUNT="$(mariadb -N "$DB" -e "SELECT COUNT(*) FROM achievements")"
echo
echo "完了しました。データベース: $DB / 業績: ${COUNT}件"
echo "次に、仮想環境を有効にして、管理者を作ります:"
echo "  source .venv/bin/activate"
echo "  python create_admin.py"

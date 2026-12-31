#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""Gyoseki（MariaDB 版）の導入と更新を行う。

行うこと：
1. venv の用意と、依存パッケージの導入
2. .env の作成（無ければ対話で作る。あればそのまま使う＝更新の扱いになる）
3. データベースの構造の照合（不足があれば、控えを促してから追加）と、マスターの投入
4. 管理者の作成（まだ誰もいなければ）
5. 常駐の登録（macOS は LaunchAgent、Linux は systemd のユーザーサービス）
6. 疎通の確認

使い方：python3 tools/install_server.py [--yes]
（--yes は、スキーマ追加の確認を省略する）
"""
import argparse
import getpass
import os
import platform
import plistlib
import secrets
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENV = ROOT / ".venv"
ENV_FILE = ROOT / ".env"
LABEL = "net.kumecchi.gyoseki"


def venv_python():
    if platform.system() == "Windows":
        return VENV / "Scripts" / "python.exe"
    return VENV / "bin" / "python"


def step(message):
    print(f"\n== {message}")


def run(command, **kwargs):
    print("+", " ".join(str(c) for c in command))
    return subprocess.run([str(c) for c in command], **kwargs)


def run_checked(command, **kwargs):
    result = run(command, **kwargs)
    if result.returncode != 0:
        print(f"失敗しました（終了コード {result.returncode}）。処理を中止します。")
        sys.exit(1)
    return result


def ensure_venv():
    step("実行環境の用意")
    if not venv_python().exists():
        run_checked([sys.executable, "-m", "venv", VENV])
    run_checked([venv_python(), "-m", "pip", "install", "--quiet",
                 "-r", ROOT / "requirements.txt"])
    print("用意できました。")


def ask(prompt, default=""):
    suffix = f"（既定：{default}）" if default else ""
    value = input(f"{prompt}{suffix}: ").strip()
    return value or default


def detect_lan_ip():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def write_env():
    step("接続設定（.env）")
    if ENV_FILE.exists():
        print(".env はすでにあります。そのまま使います。")
        return
    print("データベースへの接続先を教えてください。")
    print("（旧版の .env がある場合は、その値が使えます）")
    values = {}
    values["DB_HOST"] = ask("DB のホスト", "127.0.0.1")
    values["DB_PORT"] = ask("DB のポート", "3306")
    values["DB_NAME"] = ask("DB の名前", "gyoseki")
    values["DB_USER"] = ask("DB のユーザー", "gyoseki_app")
    while True:
        password = getpass.getpass("DB のパスワード: ")
        if password:
            break
        print("パスワードを入力してください。")
    values["DB_PASSWORD"] = password
    values["FLASK_SECRET_KEY"] = secrets.token_hex(32)
    bind_host = ask("待ち受けるアドレス", detect_lan_ip())
    values["GYOSEKI_BIND_HOST"] = bind_host
    values["GYOSEKI_BIND_PORT"] = ask("待ち受けるポート", "5050")
    values["GYOSEKI_ALLOWED_CLIENT_IPS"] = ask(
        "接続を許可する元（カンマ区切り）", f"{bind_host},127.0.0.1")
    # LAN 内の HTTP 前提のため、セッション Cookie の Secure 属性は外す。
    # HTTPS の後ろに置く場合は、.env で SESSION_COOKIE_SECURE=1 に変える。
    values["SESSION_COOKIE_SECURE"] = "0"

    lines = [f"{key}={value}" for key, value in values.items()]
    fd = os.open(ENV_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f".env を作りました（{ENV_FILE}、権限600）。")


def read_env():
    values = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip()
    return values


def check_schema(assume_yes):
    step("データベースの構造の照合")
    schema_check = ROOT / "tools" / "schema_check.py"
    result = run([venv_python(), schema_check])
    if result.returncode == 0:
        run_checked([venv_python(), schema_check, "--seed"])
        return
    if result.returncode != 2:
        print("照合に失敗しました。.env の接続先を確認してください。")
        sys.exit(1)
    db_name = read_env().get("DB_NAME", "gyoseki")
    print("不足分を追加する前に、データベースの控えを取ってください。例：")
    print(f"  mysqldump -u <ユーザー> -p {db_name} > gyoseki-backup-$(date +%Y%m%d).sql")
    if not assume_yes:
        answer = input("控えを取りましたか。追加してよいですか（y/N）: ").strip().lower()
        if answer != "y":
            print("中止しました。追加するには、もう一度実行してください。")
            sys.exit(0)
    run_checked([venv_python(), schema_check, "--apply", "--seed"])


def ensure_admin():
    step("管理者の確認")
    snippet = (
        "from app import create_app; from app.extensions import db;"
        "from app.models import AdminUser;"
        "app = create_app(); ctx = app.app_context(); ctx.push();"
        "print(db.session.query(AdminUser).count())"
    )
    result = run([venv_python(), "-c", snippet], capture_output=True, text=True)
    count = None
    if result.returncode == 0:
        try:
            count = int(result.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            count = None
    if count is None:
        print("管理者の数を確認できませんでした。出力：")
        print(result.stdout)
        print(result.stderr)
        sys.exit(1)
    if count > 0:
        print(f"管理者は {count} 件あります。作成は飛ばします。")
        return
    print("管理者がまだいません。作成します。")
    run_checked([venv_python(), ROOT / "create_admin.py"])


def register_service():
    step("常駐の登録")
    system = platform.system()
    python = venv_python()
    if system == "Darwin":
        plist_path = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
        plist_path.parent.mkdir(parents=True, exist_ok=True)
        log_path = Path.home() / "Library" / "Logs" / "gyoseki.log"
        data = {
            "Label": LABEL,
            "ProgramArguments": [str(python), str(ROOT / "run_server.py")],
            "WorkingDirectory": str(ROOT),
            "RunAtLoad": True,
            "KeepAlive": True,
            "StandardOutPath": str(log_path),
            "StandardErrorPath": str(log_path),
        }
        with open(plist_path, "wb") as f:
            plistlib.dump(data, f)
        run(["launchctl", "unload", plist_path])
        run_checked(["launchctl", "load", "-w", plist_path])
        print(f"LaunchAgent を登録しました（{plist_path}）。")
    elif system == "Linux":
        unit_dir = Path.home() / ".config" / "systemd" / "user"
        unit_dir.mkdir(parents=True, exist_ok=True)
        unit_path = unit_dir / "gyoseki.service"
        unit_path.write_text(
            "[Unit]\nDescription=Gyoseki (MariaDB)\nAfter=network.target\n\n"
            "[Service]\n"
            f"WorkingDirectory={ROOT}\n"
            f"ExecStart={python} {ROOT / 'run_server.py'}\n"
            "Restart=on-failure\n\n"
            "[Install]\nWantedBy=default.target\n",
            encoding="utf-8",
        )
        run_checked(["systemctl", "--user", "daemon-reload"])
        run_checked(["systemctl", "--user", "enable", "--now", "gyoseki.service"])
        print(f"systemd のユーザーサービスを登録しました（{unit_path}）。")
    elif system == "Windows":
        bat = ROOT / "start_server.bat"
        bat.write_text(
            "@echo off\n"
            f'"{python}" "{ROOT / "run_server.py"}"\n',
            encoding="utf-8",
        )
        print("Windows では、常駐の自動登録はまだ用意していません。")
        print(f"起動用の {bat.name} を作りました。常駐させる場合は、タスクスケジューラに登録してください。")
    else:
        print(f"この OS（{system}）の常駐登録は用意していません。")
        print(f"起動は：{python} {ROOT / 'run_server.py'}")


def check_health():
    step("疎通の確認")
    values = read_env()
    host = values.get("GYOSEKI_BIND_HOST", "127.0.0.1")
    port = values.get("GYOSEKI_BIND_PORT", "5050")
    url = f"http://{host}:{port}/healthz"
    for _ in range(15):
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if response.status == 200:
                    print(f"応答を確認しました：{url}")
                    print(f"ログイン画面：http://{host}:{port}/auth/login")
                    return
        except OSError:
            time.sleep(1)
    print(f"{url} への接続を確認できませんでした。ログを確認してください。")


def main():
    parser = argparse.ArgumentParser(description="Gyoseki（MariaDB 版）の導入と更新")
    parser.add_argument("--yes", action="store_true",
                        help="スキーマ追加の確認を省略する")
    args = parser.parse_args()

    os.chdir(ROOT)
    ensure_venv()
    write_env()
    check_schema(args.yes)
    ensure_admin()
    register_service()
    check_health()
    print("\n完了しました。")


if __name__ == "__main__":
    main()

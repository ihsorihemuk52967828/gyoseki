# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""個人利用モードのランチャー：空いているポートで起動し、ブラウザを開く。

使い方:  python launcher.py
"""
import json
import os
import signal
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

from waitress import create_server

from app import create_app
from app.config import Config

HOME = Config.HOME_DIR
PORT_FILE = HOME / "port.json"
PREFERRED = (5050, 5051, 5052, 5053, 5054)


def port_is_free(port):
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def pick_port():
    for port in PREFERRED:
        if port_is_free(port):
            return port
    with socket.socket() as s:                # 候補がすべて使用中なら、OSに任せる
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def already_running():
    """前回起動した自分自身が、まだ動いているか。"""
    try:
        port = json.loads(PORT_FILE.read_text())["port"]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=1) as r:
            if r.status == 200 and json.loads(r.read()).get("app") == "gyoseki":
                return port
    except Exception:
        pass
    return None


def wait_until_ready(port, timeout=20):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=1)
            return True
        except Exception:
            time.sleep(0.2)
    return False


def main():
    if not Config.STANDALONE:
        sys.exit("このランチャーは個人利用モード専用です（DB_NAME や DATABASE_URL が設定されています）。")

    port = already_running()
    if port:
        print(f"すでに起動しています。ブラウザで開きます：http://127.0.0.1:{port}/")
        webbrowser.open(f"http://127.0.0.1:{port}/")
        return

    app = create_app()
    port = pick_port()
    HOME.mkdir(parents=True, exist_ok=True)
    PORT_FILE.write_text(json.dumps({"port": port, "pid": os.getpid()}))

    server = create_server(app, host="127.0.0.1", port=port, threads=4)
    threading.Thread(target=server.run, daemon=True).start()

    if not wait_until_ready(port):
        sys.exit("サーバーを起動できませんでした。")
    url = f"http://127.0.0.1:{port}/"
    if sys.platform == "win32":
        print(f"Gyosekiを起動しました：{url}")
        print("ブラウザで開きます。このウインドウは閉じないでください。")
        print("終了するには、このウインドウを閉じてください。")
        print("ブラウザのタブを閉じても、Gyosekiは終了しません。")
        print(f"データの保存先：{HOME}")
    elif sys.platform.startswith("linux"):
        print(f"Gyosekiを起動しました：{url}")
        print("ブラウザで開きます。終了するには、このターミナルで Ctrl+C を押してください。")
        print("ブラウザのタブを閉じても、Gyosekiは終了しません。")
        print(f"データの保存先：{HOME}")
    else:
        print(f"起動しました：{url}\n終了するには、このウインドウで Ctrl+C を押してください。")
    webbrowser.open(url)
    if sys.platform != "win32":
        signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n終了します。")
    finally:
        server.close()
        PORT_FILE.unlink(missing_ok=True)


if __name__ == "__main__":
    main()

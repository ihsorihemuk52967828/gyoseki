# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""新しい版の確認（個人利用モードだけ）。

起動時に GitHub Releases の最新版を一度だけ問い合わせ、新しい版が
あるときだけ画面で知らせる。自動では置き換えない。送るのは版の
問い合わせだけで、業績データは送らない。接続できないときは黙って
あきらめ、作業は止めない。

設定（確認するかどうか、知らせない版）は、データの保存先フォルダの
update-settings.json に置く。
"""
import json
import os
import threading
import urllib.request
from pathlib import Path

from app.version import VERSION

RELEASES_API = ("https://api.github.com/repos/"
                "ihsorihemuk52967828/gyoseki/releases/latest")
RELEASES_PAGE = "https://github.com/ihsorihemuk52967828/gyoseki/releases"
SETTINGS_NAME = "update-settings.json"


def _parts(version):
    text = str(version).strip().lstrip("vV")
    result = []
    for piece in text.split("."):
        digits = ""
        for ch in piece:
            if not ch.isdigit():
                break
            digits += ch
        result.append(int(digits) if digits else 0)
    return result


def is_newer(candidate, current):
    a, b = _parts(candidate), _parts(current)
    for i in range(max(len(a), len(b))):
        x = a[i] if i < len(a) else 0
        y = b[i] if i < len(b) else 0
        if x != y:
            return x > y
    return False


def load_settings(home_dir):
    try:
        data = json.loads((Path(home_dir) / SETTINGS_NAME).read_text())
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {}


def save_settings(home_dir, settings):
    try:
        home = Path(home_dir)
        home.mkdir(parents=True, exist_ok=True)
        (home / SETTINGS_NAME).write_text(
            json.dumps(settings, ensure_ascii=False, indent=2))
    except Exception:
        pass


def check_enabled(home_dir):
    return load_settings(home_dir).get("check_at_launch", True) is not False


def fetch_latest(timeout=10):
    """最新版の (版, 配布ページURL) を返す。失敗したら None。"""
    request = urllib.request.Request(RELEASES_API, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": f"Gyoseki/{VERSION}",
    })
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                return None
            data = json.loads(response.read())
    except Exception:
        return None
    tag = data.get("tag_name")
    if not tag:
        return None
    return tag.lstrip("vV"), data.get("html_url") or RELEASES_PAGE


class UpdateChecker:
    """起動時に一度だけ確認し、結果を保持する。"""

    def __init__(self, home_dir):
        self.home_dir = Path(home_dir)
        self._lock = threading.Lock()
        self._result = None      # (版, URL) または None
        self._checked = False

    def start(self):
        if os.environ.get("GYOSEKI_UPDATE_CHECK") == "0" \
                or not check_enabled(self.home_dir):
            self._checked = True
            return
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        result = fetch_latest()
        with self._lock:
            self._result = result
            self._checked = True

    def check_now(self):
        """手動確認。設定で止めていても、その場で一度だけ問い合わせる。"""
        result = fetch_latest()
        with self._lock:
            self._result = result
            self._checked = True
        return self.status(manual=True)

    def status(self, manual=False):
        """画面へ渡す状態。新しい版があり、知らせるべきときだけ中身が入る。"""
        settings = load_settings(self.home_dir)
        with self._lock:
            result, checked = self._result, self._checked
        status = {
            "current": VERSION,
            "checked": checked,
            "enabled": settings.get("check_at_launch", True) is not False,
            "latest": result[0] if result else None,
            "update_available": False,
            "url": None,
        }
        if result and is_newer(result[0], VERSION) \
                and (manual or settings.get("skipped_version") != result[0]):
            status["update_available"] = True
            status["url"] = result[1]
        return status

    def apply_action(self, action, version=None):
        settings = load_settings(self.home_dir)
        if action == "skip" and version:
            settings["skipped_version"] = version
        elif action == "disable":
            settings["check_at_launch"] = False
        elif action == "enable":
            settings["check_at_launch"] = True
        else:
            return False
        save_settings(self.home_dir, settings)
        return True

# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""復旧用の符号：発行、照合、連続失敗の制限。"""
import re
import secrets
import time

from werkzeug.security import check_password_hash, generate_password_hash

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"    # 0/O、1/I など、読み間違えやすい文字を除く
GROUPS, GROUP_LEN = 5, 4                         # 20文字（約100ビット）
MAX_FAILURES = 5
LOCK_SECONDS = 600

_failures = []
DUMMY_HASH = generate_password_hash("dummy")     # 存在しないユーザーでも、同じだけ時間をかける


def new_code():
    chars = "".join(secrets.choice(ALPHABET) for _ in range(GROUPS * GROUP_LEN))
    return "-".join(chars[i:i + GROUP_LEN] for i in range(0, len(chars), GROUP_LEN))


def normalize(code):
    """大文字小文字・ハイフン・空白の違いは、無視する。"""
    return re.sub(r"[^A-Z0-9]", "", (code or "").upper())


def hash_code(code):
    return generate_password_hash(normalize(code))


def check_code(stored_hash, code):
    return bool(stored_hash) and check_password_hash(stored_hash, normalize(code))


def locked_seconds():
    """操作できない残り秒数（制限中でなければ 0）。"""
    now = time.time()
    _failures[:] = [t for t in _failures if now - t < LOCK_SECONDS]
    if len(_failures) >= MAX_FAILURES:
        return max(1, int(LOCK_SECONDS - (now - _failures[0])))
    return 0


def record_failure():
    _failures.append(time.time())


def reset_failures():
    _failures.clear()

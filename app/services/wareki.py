# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""date_display（原表記）から年・月を読み取る。

DBには何も書き込まない。date_start が未設定の業績でも並べ替え・年の絞り込みが
できるように、表示用の原表記から年月を機械的に読み取るだけである。
年月のみの表記から日を補完することはしない。
"""
import re

# 元号の「元年」= 西暦(元号開始年)+1 となるよう、開始年の前年を基準にする
_ERA_BASE = {
    "明治": 1867,
    "大正": 1911,
    "昭和": 1925,
    "平成": 1988,
    "令和": 2018,
}

_FULLWIDTH = str.maketrans("０１２３４５６７８９", "0123456789")

_ERA_RE = re.compile(
    r"(明治|大正|昭和|平成|令和)\s*(元|\d{1,2})\s*年(?:\s*(\d{1,2})\s*月)?"
)
_AD_RE = re.compile(r"(?<!\d)(\d{4})\s*年(?:\s*(\d{1,2})\s*月)?")


def parse_display_date(text):
    """(年, 月または None) を返す。読み取れなければ None。

    期間の表記（例：平成７年～平成９年）は開始側を採る。
    """
    if not text:
        return None

    normalized = str(text).translate(_FULLWIDTH)

    match = _ERA_RE.search(normalized)
    if match:
        era, year_text, month_text = match.groups()
        year = _ERA_BASE[era] + (1 if year_text == "元" else int(year_text))
        return year, _valid_month(month_text)

    match = _AD_RE.search(normalized)
    if match:
        year_text, month_text = match.groups()
        return int(year_text), _valid_month(month_text)

    return None


def _valid_month(month_text):
    if not month_text:
        return None
    month = int(month_text)
    return month if 1 <= month <= 12 else None

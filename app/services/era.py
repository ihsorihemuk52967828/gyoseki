# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""和暦・西暦の変換。

日付の原表記は和暦のまま保持し（仕様書 4.6）、出力のときだけ、和暦か西暦かを選ぶ。
"""
import datetime
import re

_FW_DIGITS = str.maketrans("０１２３４５６７８９", "0123456789")

# 元号の開始日（新しい順）。年の表示は、開始年の前年を基準にする。
_ERA_STARTS = [
    ("令和", datetime.date(2019, 5, 1)),
    ("平成", datetime.date(1989, 1, 8)),
    ("昭和", datetime.date(1926, 12, 25)),
    ("大正", datetime.date(1912, 7, 30)),
    ("明治", datetime.date(1868, 1, 25)),
]
ERA_BASE = {"明治": 1867, "大正": 1911, "昭和": 1925, "平成": 1988, "令和": 2018}

_WA_RE = re.compile(r"(明治|大正|昭和|平成|令和)\s*(元|[0-9０-９]+)\s*年")
_AD_RE = re.compile(
    r"(?<![0-9０-９])([0-9０-９]{4})\s*年(?![度代])"
    r"(?:\s*([0-9０-９]{1,2})\s*月)?(?:\s*([0-9０-９]{1,2})\s*日)?"
)


def era_of(d):
    """date → (元号, 年)。明治より前は ValueError。"""
    for name, start in _ERA_STARTS:
        if d >= start:
            return name, d.year - ERA_BASE[name]
    raise ValueError(f"対応していない日付です: {d}")


def _wareki_year(name, n):
    return f"{name}{'元' if n == 1 else n}年"


def date_to_text(d, era="wareki", parts="ym"):
    """date を「令和8年3月」「2026年3月」の形にする。parts は y / ym / ymd。"""
    if era == "seireki":
        head = f"{d.year}年"
    else:
        head = _wareki_year(*era_of(d))
    if parts == "y":
        return head
    text = head + f"{d.month}月"
    if parts == "ymd":
        text += f"{d.day}日"
    return text


def convert_era_text(text, era):
    """文字列中の年を、指定の方式（wareki / seireki）に統一する。

    月・日の表記はそのままにする。「2005–2007年度」のような年度は変換しない。
    """
    if not text:
        return text
    if era == "seireki":
        def to_ad(m):
            n = 1 if m.group(2) == "元" else int(m.group(2).translate(_FW_DIGITS))
            return f"{ERA_BASE[m.group(1)] + n}年"
        return _WA_RE.sub(to_ad, text)

    def to_wa(m):
        year = int(m.group(1).translate(_FW_DIGITS))
        month = int(m.group(2).translate(_FW_DIGITS)) if m.group(2) else 12
        day = int(m.group(3).translate(_FW_DIGITS)) if m.group(3) else 28
        try:
            name, n = era_of(datetime.date(year, month, day))
        except ValueError:
            return m.group(0)
        out = _wareki_year(name, n)
        if m.group(2):
            out += f"{month}月"
        if m.group(3):
            out += f"{day}日"
        return out
    return _AD_RE.sub(to_wa, text)

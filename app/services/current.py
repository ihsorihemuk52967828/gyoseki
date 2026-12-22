# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""ログイン中の利用者が扱う研究者を決める。データ分離の要（1か所）。

1アカウント＝1研究者（admin_users.researcher_id）。利用者は、自分の研究者のデータだけを扱える。
管理者でも、他の利用者の研究者のデータは扱えない（仕様書 4.4）。

互換: researcher_id が未設定の旧アカウントは、研究者が1人だけのときに限り、その人を扱う。
研究者が2人以上いるのに未設定のアカウントは、何も扱えない（安全側）。
"""
from flask import abort
from flask_login import current_user

from app.extensions import db
from app.models import Researcher


def current_researcher():
    """扱う研究者（Researcher）。いなければ None。"""
    if not current_user.is_authenticated:
        return None

    researcher_id = getattr(current_user, "researcher_id", None)
    if researcher_id:
        researcher = db.session.get(Researcher, researcher_id)
        return researcher if researcher is not None and researcher.deleted_at is None else None

    rows = db.session.execute(
        db.select(Researcher).where(Researcher.deleted_at.is_(None)).limit(2)
    ).scalars().all()
    return rows[0] if len(rows) == 1 else None


def require_researcher():
    researcher = current_researcher()
    if researcher is None:
        abort(404)
    return researcher


def owned_or_404(record):
    """自分の研究者の記録だけを返す。他の人の記録は、存在しないものとして扱う（404）。"""
    researcher = require_researcher()
    if record is None or record.researcher_id != researcher.researcher_id:
        abort(404)
    return record

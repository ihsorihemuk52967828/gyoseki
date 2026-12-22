# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""公開用ルート（認証不要・読み取り専用）。

  /publications          公開用の業績一覧ページ（HTML）
  /api/v1/publications   JSON API
  /embed/publications    他サイト（WordPress等）に埋め込むHTML断片

公開条件は app/services/publications.py に集約している。
管理者としてログイン済みの場合に限り、/publications?preview=1 で
非公開データを含む全件を確認できる（キャッシュ不可・検索エンジン除外）。
"""
import json
import re
from datetime import datetime, timezone

from flask import Response, abort, current_app, render_template, request
from flask_login import current_user

from app.routes import public_bp
from app.services import publications as svc
from app.services.current import current_researcher

PUBLIC_CACHE = "public, max-age=300"
MAX_KEYWORD_LENGTH = 100


def _parse_year(value):
    try:
        year = int(value)
    except (TypeError, ValueError):
        return None
    return year if 1900 <= year <= 2100 else None


def _filters(catalog):
    codes = {code for code, _ in catalog}

    type_code = svc.normalize_type(request.args.get("type", "").strip() or None)
    if type_code not in codes:
        type_code = None

    keyword = request.args.get("q", "").strip()[:MAX_KEYWORD_LENGTH] or None
    order = "asc" if request.args.get("order") == "asc" else "desc"

    return {
        "type_code": type_code,
        "year_from": _parse_year(request.args.get("year_from")),
        "year_to": _parse_year(request.args.get("year_to")),
        "keyword": keyword,
        "order": order,
    }


def _load(preview=False):
    if preview:
        # プレビューは、ログイン中の利用者の研究者だけ（他の人の非公開データは見せない）
        researcher = current_researcher()
    else:
        researcher = svc.get_researcher(slug=request.args.get("researcher") or None)
    if researcher is None:
        abort(404)

    catalog = svc.type_catalog()
    filters = _filters(catalog)
    items = svc.fetch_achievements(researcher, preview=preview, **filters)

    return researcher, catalog, filters, items


def _researcher_summary(researcher):
    return {
        "name": researcher.name_ja,
        "name_en": researcher.name_en,
        "affiliation": researcher.affiliation,
        "position": researcher.position,
        "research_field": researcher.research_field,
        "website_url": researcher.website_url,
        "orcid": researcher.orcid,
        "researchmap_url": researcher.researchmap_url,
    }


@public_bp.get("/publications")
def publications_page():
    # 公開専用サービスでは、ログインの仕組み自体がないためプレビューは使えない
    preview = (
        request.args.get("preview") == "1"
        and not current_app.config.get("PUBLIC_ONLY")
        and current_user.is_authenticated
    )

    researcher, catalog, filters, items = _load(preview=preview)
    groups = svc.group_by_type(items, catalog)

    response = Response(
        render_template(
            "public/publications.html",
            researcher=researcher,
            catalog=catalog,
            filters=filters,
            groups=groups,
            count=len(items),
            preview=preview,
            self_name=researcher.name_ja,
        )
    )
    response.headers["Cache-Control"] = "no-store" if preview else PUBLIC_CACHE
    if preview:
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response


@public_bp.get("/embed/publications")
def publications_embed():
    researcher, catalog, filters, items = _load()
    groups = svc.group_by_type(items, catalog)

    html = render_template(
        "public/embed.html",
        groups=groups,
        count=len(items),
        with_style=request.args.get("nostyle") != "1",
        self_name=researcher.name_ja,
    )
    # 埋め込み先のテーマやフィルタ（自動整形・pre系のCSSなど）が、テンプレートの改行や
    # インデントを空行・字下げとして表示することがある。連続する空白は1つにまとめる。
    # 全角空白（U+3000）などは本文の一部なので、半角の空白・タブ・改行だけを対象にする。
    html = re.sub(r"[ \t\r\n]+", " ", html).strip()

    response = Response(html)
    response.headers["Cache-Control"] = PUBLIC_CACHE
    return response


@public_bp.get("/api/v1/publications")
def publications_api():
    researcher, catalog, filters, items = _load()

    for item in items:
        item.pop("search_text", None)

    payload = {
        "researcher": _researcher_summary(researcher),
        "types": [{"code": code, "name": name} for code, name in catalog],
        "count": len(items),
        "items": items,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }

    response = Response(
        json.dumps(payload, ensure_ascii=False),
        mimetype="application/json",
    )
    response.headers["Cache-Control"] = PUBLIC_CACHE
    return response


@public_bp.after_request
def add_cors_header(response):
    """ブラウザから直接APIを呼ぶ外部サイトを、許可リストに限って認める。"""
    if request.path != "/api/v1/publications":
        return response

    allowed = current_app.config.get("PUBLIC_API_ALLOWED_ORIGINS", [])
    origin = request.headers.get("Origin")

    if origin and origin in allowed:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"
    return response

# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
from flask import render_template
from flask_login import current_user, login_required

from app.routes import main_bp


@main_bp.get("/")
@login_required
def index():
    return render_template("main/index.html", user=current_user)
from app.routes import exports  # noqa: E402,F401
from app.routes import profile_page  # noqa: E402,F401
from app.routes import backup  # noqa: E402,F401

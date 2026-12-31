# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
from flask import Blueprint


auth_bp = Blueprint("auth", __name__, url_prefix="/auth")
main_bp = Blueprint("main", __name__)
public_bp = Blueprint("public", __name__)

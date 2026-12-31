# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    String,
    Text,
    text,
)
from app.models.dbtypes import BIGINT

from app.extensions import db


class ResearcherPrivate(db.Model):
    __tablename__ = "researcher_private"

    researcher_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "researchers.researcher_id",
            name="fk_researcher_private_researcher",
            onupdate="CASCADE",
        ),
        primary_key=True,
    )
    birth_date = db.Column(Date)
    nationality = db.Column(String(100))
    address = db.Column(Text)
    email_private = db.Column(String(254))
    phone_home = db.Column(String(50))
    phone_mobile = db.Column(String(50))
    emergency_contact = db.Column(Text)
    created_at = db.Column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    updated_at = db.Column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
        server_onupdate=text("CURRENT_TIMESTAMP"),
    )
    # 2026-11-27 追加（deploy/sql/006_add_private_fields.sql）
    gender = db.Column(String(20))
    nickname = db.Column(String(100))
    nickname_kana = db.Column(String(100))

    researcher = db.relationship("Researcher")

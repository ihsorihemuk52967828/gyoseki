# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
from sqlalchemy import (
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from app.models.dbtypes import BIGINT, TINYINT
from sqlalchemy.types import DateTime

from app.extensions import db


class ExportTemplate(db.Model):
    __tablename__ = "export_templates"

    __table_args__ = (
        Index("idx_export_templates_active", "is_active"),
    )

    template_id = db.Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )
    template_name = db.Column(String(200), nullable=False)
    template_type = db.Column(String(50), nullable=False)
    template_path = db.Column(String(1000))
    is_active = db.Column(
        TINYINT,
        nullable=False,
        server_default=text("1"),
    )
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


class ExportCategoryMapping(db.Model):
    __tablename__ = "export_category_mappings"

    __table_args__ = (
        UniqueConstraint(
            "template_id",
            "source_type",
            "source_category_code",
            name="uq_export_category_mapping",
        ),
        Index("idx_export_category_template", "template_id"),
    )

    mapping_id = db.Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )
    template_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "export_templates.template_id",
            name="fk_export_category_template",
            ondelete="CASCADE",
            onupdate="CASCADE",
        ),
        nullable=False,
    )
    source_type = db.Column(String(50), nullable=False)
    source_category_code = db.Column(String(30), nullable=False)
    output_category_name = db.Column(String(200), nullable=False)
    display_order = db.Column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )

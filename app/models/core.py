# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
from sqlalchemy import (
    CHAR,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from app.models.dbtypes import BIGINT, TINYINT
from sqlalchemy.orm import relationship

from app.extensions import db


class Researcher(db.Model):
    __tablename__ = "researchers"

    __table_args__ = (
        UniqueConstraint(
            "profile_slug",
            name="uq_researchers_profile_slug",
        ),
        Index("idx_researchers_name", "name_ja"),
        Index("idx_researchers_active", "is_active"),
    )

    researcher_id = db.Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )
    name_ja = db.Column(String(100), nullable=False)
    name_kana = db.Column(String(100))
    name_en = db.Column(String(200))
    research_field = db.Column(Text)
    research_keywords = db.Column(Text)
    profile_text = db.Column(Text)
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
    deleted_at = db.Column(DateTime)
    affiliation = db.Column(String(300))
    position = db.Column(String(200))
    profile_slug = db.Column(String(100))
    profile_image_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "attachments.attachment_id",
            name="fk_researchers_profile_image",
            ondelete="SET NULL",
        ),
    )
    website_url = db.Column(String(1000))
    orcid = db.Column(String(100))
    researchmap_url = db.Column(String(1000))
    is_public = db.Column(
        TINYINT,
        nullable=False,
        server_default=text("0"),
    )

    profile_image = relationship("Attachment")


class Person(db.Model):
    __tablename__ = "persons"

    __table_args__ = (
        Index("idx_persons_name", "name_ja"),
        Index("idx_persons_kana", "name_kana"),
    )

    person_id = db.Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )
    name_ja = db.Column(String(200), nullable=False)
    name_kana = db.Column(String(200))
    name_en = db.Column(String(200))
    affiliation = db.Column(String(300))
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


class Attachment(db.Model):
    __tablename__ = "attachments"

    __table_args__ = (
        Index("idx_attachments_public", "is_public"),
        Index("idx_attachments_checksum", "checksum_sha256"),
    )

    attachment_id = db.Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )
    original_filename = db.Column(String(255), nullable=False)
    stored_filename = db.Column(String(255), nullable=False)
    storage_path = db.Column(String(1000), nullable=False)
    mime_type = db.Column(String(100))
    file_size = db.Column(BIGINT(unsigned=True))
    checksum_sha256 = db.Column(CHAR(64))
    is_public = db.Column(
        TINYINT,
        nullable=False,
        server_default=text("0"),
    )
    created_at = db.Column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

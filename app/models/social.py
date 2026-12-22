# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from app.models.dbtypes import BIGINT, TINYINT

from app.extensions import db


class SocialActivityCategory(db.Model):
    __tablename__ = "social_activity_categories"

    __table_args__ = (
        UniqueConstraint(
            "category_code",
            name="uq_social_activity_category_code",
        ),
    )

    category_id = db.Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )
    category_code = db.Column(String(20), nullable=False)
    category_name = db.Column(String(200), nullable=False)
    display_order = db.Column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )
    is_active = db.Column(
        TINYINT,
        nullable=False,
        server_default=text("1"),
    )

    activities = db.relationship(
        "SocialActivity",
        back_populates="category",
    )


class SocialActivity(db.Model):
    __tablename__ = "social_activities"

    __table_args__ = (
        Index("idx_social_activities_researcher", "researcher_id"),
        Index("idx_social_activities_start_date", "start_date"),
        Index("idx_social_activities_public", "is_public"),
        Index("idx_social_activities_category", "category_id"),
    )

    social_activity_id = db.Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )
    researcher_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "researchers.researcher_id",
            name="fk_social_activities_researcher",
            onupdate="CASCADE",
        ),
        nullable=False,
    )
    category_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "social_activity_categories.category_id",
            name="fk_social_activities_category",
            onupdate="CASCADE",
        ),
        nullable=False,
    )
    title = db.Column(String(500), nullable=False)
    organizer = db.Column(String(300))
    date_display = db.Column(String(100))
    start_date = db.Column(Date)
    end_date = db.Column(Date)
    description = db.Column(Text)
    is_public = db.Column(
        TINYINT,
        nullable=False,
        server_default=text("0"),
    )
    display_order = db.Column(
        Integer,
        nullable=False,
        server_default=text("0"),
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

    researcher = db.relationship("Researcher")
    category = db.relationship(
        "SocialActivityCategory",
        back_populates="activities",
    )


class SocietyMembership(db.Model):
    __tablename__ = "society_memberships"

    __table_args__ = (
        Index("idx_memberships_researcher", "researcher_id"),
        Index("idx_memberships_organization", "organization_name"),
    )

    membership_id = db.Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )
    researcher_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "researchers.researcher_id",
            name="fk_memberships_researcher",
            onupdate="CASCADE",
        ),
        nullable=False,
    )
    organization_name = db.Column(String(200), nullable=False)
    membership_type = db.Column(String(100))
    start_date = db.Column(Date)
    end_date = db.Column(Date)
    remarks = db.Column(Text)
    display_order = db.Column(
        Integer,
        nullable=False,
        server_default=text("0"),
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
    is_public = db.Column(
        TINYINT,
        nullable=False,
        server_default=text("0"),
    )

    researcher = db.relationship("Researcher")

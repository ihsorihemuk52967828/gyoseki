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


class EducationActivity(db.Model):
    __tablename__ = "education_activities"

    __table_args__ = (
        Index(
            "idx_education_activities_researcher",
            "researcher_id",
        ),
        Index(
            "idx_education_activities_start_date",
            "start_date",
        ),
        Index(
            "idx_education_activities_public",
            "is_public",
        ),
    )

    activity_id = db.Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )
    researcher_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "researchers.researcher_id",
            name="fk_education_activities_researcher",
            onupdate="CASCADE",
        ),
        nullable=False,
    )
    title = db.Column(String(500), nullable=False)
    date_display = db.Column(String(500))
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

    category_links = db.relationship(
        "EducationActivityCategoryLink",
        back_populates="activity",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class EducationActivityCategory(db.Model):
    __tablename__ = "education_activity_categories"

    __table_args__ = (
        UniqueConstraint(
            "category_code",
            name="uq_education_activity_category_code",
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

    activity_links = db.relationship(
        "EducationActivityCategoryLink",
        back_populates="category",
    )


class EducationActivityCategoryLink(db.Model):
    __tablename__ = "education_activity_category_links"

    __table_args__ = (
        Index(
            "idx_education_activity_links_category",
            "category_id",
        ),
    )

    activity_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "education_activities.activity_id",
            name="fk_education_activity_links_activity",
            ondelete="CASCADE",
            onupdate="CASCADE",
        ),
        primary_key=True,
    )
    category_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "education_activity_categories.category_id",
            name="fk_education_activity_links_category",
            onupdate="CASCADE",
        ),
        primary_key=True,
    )

    activity = db.relationship(
        "EducationActivity",
        back_populates="category_links",
    )

    category = db.relationship(
        "EducationActivityCategory",
        back_populates="activity_links",
    )

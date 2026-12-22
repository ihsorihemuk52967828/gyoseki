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
from sqlalchemy.orm import relationship

from app.extensions import db


class Achievement(db.Model):
    __tablename__ = "achievements"

    __table_args__ = (
        Index("idx_achievements_researcher", "researcher_id"),
        Index("idx_achievements_type", "achievement_type"),
        Index("idx_achievements_date", "date_start"),
        Index("idx_achievements_public", "is_public"),
        Index("idx_achievements_deleted", "deleted_at"),
    )

    achievement_id = db.Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )
    researcher_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "researchers.researcher_id",
            name="fk_achievements_researcher",
            onupdate="CASCADE",
        ),
        nullable=False,
    )
    achievement_type = db.Column(String(50), nullable=False)
    title = db.Column(String(500), nullable=False)
    subtitle = db.Column(String(500))
    title_en = db.Column(String(500))
    date_display = db.Column(String(100))
    date_start = db.Column(Date)
    date_end = db.Column(Date)
    publication_status = db.Column(String(50))
    abstract = db.Column(Text)
    peer_reviewed = db.Column(TINYINT)
    is_single_authored = db.Column(TINYINT)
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

    detail = relationship(
        "AchievementDetail",
        back_populates="achievement",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    authors = relationship(
        "AchievementAuthor",
        back_populates="achievement",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="AchievementAuthor.author_order",
    )

    category_links = relationship(
        "AchievementCategoryLink",
        back_populates="achievement",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    attachments = relationship(
        "AchievementAttachment",
        back_populates="achievement",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="AchievementAttachment.display_order",
    )


class AchievementDetail(db.Model):
    __tablename__ = "achievement_details"

    achievement_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "achievements.achievement_id",
            name="fk_achievement_details_achievement",
            ondelete="CASCADE",
            onupdate="CASCADE",
        ),
        primary_key=True,
    )
    publisher = db.Column(String(300))
    journal_name = db.Column(String(300))
    conference_name = db.Column(String(300))
    volume = db.Column(String(50))
    issue = db.Column(String(50))
    pages = db.Column(String(100))
    isbn = db.Column(String(30))
    doi = db.Column(String(255))
    url = db.Column(String(1000))
    language = db.Column(String(50))
    remarks = db.Column(Text)

    achievement = relationship(
        "Achievement",
        back_populates="detail",
    )


class AchievementAuthor(db.Model):
    __tablename__ = "achievement_authors"

    __table_args__ = (
        UniqueConstraint(
            "achievement_id",
            "author_order",
            name="uq_achievement_author_order",
        ),
        Index("idx_achievement_authors_person", "person_id"),
    )

    achievement_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "achievements.achievement_id",
            name="fk_achievement_authors_achievement",
            ondelete="CASCADE",
            onupdate="CASCADE",
        ),
        primary_key=True,
    )
    person_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "persons.person_id",
            name="fk_achievement_authors_person",
            onupdate="CASCADE",
        ),
        primary_key=True,
    )
    author_name_display = db.Column(String(300))
    author_order = db.Column(Integer, nullable=False)
    contribution = db.Column(Text)
    contribution_status = db.Column(String(50))

    achievement = relationship(
        "Achievement",
        back_populates="authors",
    )

    person = relationship("Person")


class AchievementCategory(db.Model):
    __tablename__ = "achievement_categories"

    __table_args__ = (
        UniqueConstraint(
            "category_code",
            name="uq_achievement_category_code",
        ),
        Index(
            "idx_achievement_category_parent",
            "parent_category_id",
        ),
    )

    category_id = db.Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )
    category_code = db.Column(String(30), nullable=False)
    category_name = db.Column(String(200), nullable=False)
    parent_category_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "achievement_categories.category_id",
            name="fk_achievement_category_parent",
            onupdate="CASCADE",
        ),
    )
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

    parent = relationship(
        "AchievementCategory",
        remote_side=[category_id],
        back_populates="children",
    )

    children = relationship(
        "AchievementCategory",
        back_populates="parent",
    )

    achievement_links = relationship(
        "AchievementCategoryLink",
        back_populates="category",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class AchievementCategoryLink(db.Model):
    __tablename__ = "achievement_category_links"

    __table_args__ = (
        Index(
            "idx_achievement_category_links_category",
            "category_id",
        ),
    )

    achievement_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "achievements.achievement_id",
            name="fk_achievement_category_links_achievement",
            ondelete="CASCADE",
            onupdate="CASCADE",
        ),
        primary_key=True,
    )
    category_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "achievement_categories.category_id",
            name="fk_achievement_category_links_category",
            onupdate="CASCADE",
        ),
        primary_key=True,
    )

    achievement = relationship(
        "Achievement",
        back_populates="category_links",
    )

    category = relationship(
        "AchievementCategory",
        back_populates="achievement_links",
    )


class AchievementAttachment(db.Model):
    __tablename__ = "achievement_attachments"

    __table_args__ = (
        Index(
            "idx_achievement_attachments_attachment",
            "attachment_id",
        ),
    )

    achievement_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "achievements.achievement_id",
            name="fk_achievement_attachments_achievement",
            ondelete="CASCADE",
            onupdate="CASCADE",
        ),
        primary_key=True,
    )
    attachment_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "attachments.attachment_id",
            name="fk_achievement_attachments_attachment",
            onupdate="CASCADE",
        ),
        primary_key=True,
    )
    attachment_type = db.Column(String(50))
    display_order = db.Column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )

    achievement = relationship(
        "Achievement",
        back_populates="attachments",
    )

    attachment = relationship("Attachment")

# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    text,
)
from app.models.dbtypes import BIGINT, TINYINT

from app.extensions import db


class ResearchGrant(db.Model):
    __tablename__ = "research_grants"

    __table_args__ = (
        Index("idx_research_grants_researcher", "researcher_id"),
        Index("idx_research_grants_type", "grant_type"),
        Index("idx_research_grants_public", "is_public"),
        Index("idx_research_grants_start_date", "start_date"),
    )

    grant_id = db.Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )
    researcher_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "researchers.researcher_id",
            name="fk_research_grants_researcher",
            onupdate="CASCADE",
        ),
        nullable=False,
    )
    grant_type = db.Column(String(50), nullable=False)
    research_title = db.Column(String(500), nullable=False)
    role = db.Column(String(50))
    granting_organization = db.Column(String(300))
    collaborating_organization = db.Column(String(500))
    grant_number = db.Column(String(100))
    start_date = db.Column(Date)
    end_date = db.Column(Date)
    date_display = db.Column(String(100))
    amount = db.Column(Numeric(15, 2))
    amount_unit = db.Column(String(20))
    description = db.Column(Text)
    results = db.Column(Text)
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

    members = db.relationship(
        "ResearchGrantMember",
        back_populates="grant",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class ResearchGrantMember(db.Model):
    __tablename__ = "research_grant_members"

    __table_args__ = (
        Index("idx_grant_members_grant", "grant_id"),
        Index("idx_grant_members_person", "person_id"),
    )

    grant_member_id = db.Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )
    grant_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "research_grants.grant_id",
            name="fk_grant_members_grant",
            ondelete="CASCADE",
            onupdate="CASCADE",
        ),
        nullable=False,
    )
    person_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "persons.person_id",
            name="fk_grant_members_person",
            onupdate="CASCADE",
        ),
    )
    person_name = db.Column(String(200), nullable=False)
    member_role = db.Column(String(100))
    display_order = db.Column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )

    grant = db.relationship(
        "ResearchGrant",
        back_populates="members",
    )
    person = db.relationship("Person")

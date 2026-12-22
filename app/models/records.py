# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from app.models.dbtypes import BIGINT, TINYINT

from app.extensions import db


class CareerRecord(db.Model):
    __tablename__ = "career_records"

    __table_args__ = (
        Index("idx_career_researcher", "researcher_id"),
        Index("idx_career_start_date", "start_date"),
    )

    career_id = db.Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )
    researcher_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "researchers.researcher_id",
            name="fk_career_researcher",
            onupdate="CASCADE",
        ),
        nullable=False,
    )
    institution = db.Column(String(200), nullable=False)
    department = db.Column(String(200))
    position = db.Column(String(200))
    start_date_display = db.Column(String(100))
    start_date = db.Column(Date)
    end_date_display = db.Column(String(100))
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


class EducationRecord(db.Model):
    __tablename__ = "education_records"

    __table_args__ = (
        Index("idx_education_researcher", "researcher_id"),
        Index("idx_education_date", "event_date"),
    )

    education_id = db.Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )
    researcher_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "researchers.researcher_id",
            name="fk_education_researcher",
            onupdate="CASCADE",
        ),
        nullable=False,
    )
    institution = db.Column(String(200), nullable=False)
    faculty = db.Column(String(200))
    department = db.Column(String(200))
    course = db.Column(String(200))
    event_type = db.Column(String(50), nullable=False)
    event_date_display = db.Column(String(100))
    event_date = db.Column(Date)
    degree = db.Column(String(200))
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


class TeachingAssignment(db.Model):
    __tablename__ = "teaching_assignments"

    __table_args__ = (
        Index("idx_teaching_researcher", "researcher_id"),
        Index("idx_teaching_course", "course_name"),
    )

    teaching_id = db.Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )
    researcher_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "researchers.researcher_id",
            name="fk_teaching_researcher",
            onupdate="CASCADE",
        ),
        nullable=False,
    )
    institution = db.Column(String(200), nullable=False)
    faculty = db.Column(String(200))
    department = db.Column(String(200))
    course_name = db.Column(String(200), nullable=False)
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


class Qualification(db.Model):
    __tablename__ = "qualifications"

    __table_args__ = (
        Index("idx_qualifications_researcher", "researcher_id"),
    )

    qualification_id = db.Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )
    researcher_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "researchers.researcher_id",
            name="fk_qualifications_researcher",
            onupdate="CASCADE",
        ),
        nullable=False,
    )
    qualification_name = db.Column(String(200), nullable=False)
    acquired_date = db.Column(Date)
    date_display = db.Column(String(100))
    registration_number = db.Column(String(100))
    issuer = db.Column(String(200))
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

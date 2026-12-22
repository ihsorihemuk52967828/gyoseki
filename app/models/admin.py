# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
from flask_login import UserMixin

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from app.models.dbtypes import BIGINT, LONGTEXT, TINYINT

from app.extensions import db


class AdminUser(UserMixin, db.Model):
    __tablename__ = "admin_users"

    __table_args__ = (
        UniqueConstraint(
            "username",
            name="uq_admin_users_username",
        ),
        UniqueConstraint(
            "researcher_id",
            name="uq_admin_users_researcher",
        ),
        Index("idx_admin_users_active", "is_active"),
    )

    user_id = db.Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )
    username = db.Column(String(100), nullable=False)
    password_hash = db.Column(String(255), nullable=False)
    display_name = db.Column(String(200), nullable=False)
    role = db.Column(
        String(30),
        nullable=False,
        server_default=text("'editor'"),
    )
    is_active = db.Column(
        TINYINT,
        nullable=False,
        server_default=text("1"),
    )
    # 1アカウント＝1研究者（2026-11-27）。単独利用の旧データは NULL のまま動く（services/current.py）。
    researcher_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "researchers.researcher_id",
            name="fk_admin_users_researcher",
            ondelete="SET NULL",
            onupdate="CASCADE",
        ),
    )
    # 初期パスワードで作ったアカウントは、最初のログイン後に変更させる
    recovery_code_hash = db.Column(db.String(255))
    must_change_password = db.Column(
        TINYINT,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    last_login_at = db.Column(DateTime)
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

    audit_logs = db.relationship(
        "AuditLog",
        back_populates="admin_user",
        passive_deletes=True,
    )

    researcher = db.relationship("Researcher")

    def get_id(self):
        return str(self.user_id)


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    __table_args__ = (
        Index("idx_audit_logs_user", "user_id"),
        Index("idx_audit_logs_target", "table_name", "record_id"),
        Index("idx_audit_logs_created", "created_at"),
    )

    log_id = db.Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )
    user_id = db.Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "admin_users.user_id",
            name="fk_audit_logs_user",
            ondelete="SET NULL",
            onupdate="CASCADE",
        ),
    )
    action = db.Column(String(30), nullable=False)
    table_name = db.Column(String(100), nullable=False)
    record_id = db.Column(BIGINT(unsigned=True))
    old_values = db.Column(LONGTEXT)
    new_values = db.Column(LONGTEXT)
    created_at = db.Column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    admin_user = db.relationship(
        "AdminUser",
        back_populates="audit_logs",
    )


class SystemSetting(db.Model):
    __tablename__ = "system_settings"

    setting_key = db.Column(
        String(100),
        primary_key=True,
    )
    setting_value = db.Column(Text)
    description = db.Column(String(500))
    updated_at = db.Column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )


if __name__ == "__main__":
    pass

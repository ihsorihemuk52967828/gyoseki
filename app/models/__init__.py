# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
from app.models.achievement import (
    Achievement,
    AchievementDetail,
    AchievementAuthor,
    AchievementCategory,
    AchievementCategoryLink,
    AchievementAttachment,
)
from app.models.admin import (
    AdminUser,
    AuditLog,
    SystemSetting,
)
from app.models.core import (
    Researcher,
    Person,
    Attachment,
)
from app.models.education import (
    EducationActivity,
    EducationActivityCategory,
    EducationActivityCategoryLink,
)
from app.models.exports import (
    ExportTemplate,
    ExportCategoryMapping,
)
from app.models.grants import (
    ResearchGrant,
    ResearchGrantMember,
)
from app.models.private import ResearcherPrivate
from app.models.records import (
    CareerRecord,
    EducationRecord,
    TeachingAssignment,
    Qualification,
)
from app.models.social import (
    SocialActivityCategory,
    SocialActivity,
    SocietyMembership,
)


__all__ = [
    "Achievement",
    "AchievementDetail",
    "AchievementAuthor",
    "AchievementCategory",
    "AchievementCategoryLink",
    "AchievementAttachment",
    "AdminUser",
    "AuditLog",
    "SystemSetting",
    "Researcher",
    "Person",
    "Attachment",
    "EducationActivity",
    "EducationActivityCategory",
    "EducationActivityCategoryLink",
    "ExportTemplate",
    "ExportCategoryMapping",
    "ResearchGrant",
    "ResearchGrantMember",
    "ResearcherPrivate",
    "CareerRecord",
    "EducationRecord",
    "TeachingAssignment",
    "Qualification",
    "SocialActivityCategory",
    "SocialActivity",
    "SocietyMembership",
]

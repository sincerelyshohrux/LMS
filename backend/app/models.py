"""Imports every module's models so SQLAlchemy and Alembic see the full metadata."""

from app.core.db import Base
from app.modules.academics.models import (
    Course,
    CourseModule,
    Group,
    GroupStudent,
    Lesson,
    LessonProgress,
    LessonRelease,
)
from app.modules.access.models import Permission, Role, RolePermission, UserPermission
from app.modules.assignments.models import (
    Assignment,
    AssignmentAttachment,
    Submission,
    SubmissionFile,
)
from app.modules.attendance.models import AttendanceMark, AttendanceSession
from app.modules.audit.models import AuditLog, LoginHistory
from app.modules.auth.models import RefreshToken
from app.modules.branches.models import Branch
from app.modules.certificates.models import Certificate
from app.modules.leads.models import Lead, LeadEvent
from app.modules.media.models import LessonMaterial, MediaFile
from app.modules.notifications.models import Notification
from app.modules.payments.models import Invoice, Payment
from app.modules.quizzes.models import Quiz, QuizAttempt, QuizQuestion
from app.modules.rewards.models import CenterSetting, CoinTransaction, Redemption, Reward
from app.modules.users.models import User

__all__ = [
    "Assignment",
    "AssignmentAttachment",
    "AttendanceMark",
    "AttendanceSession",
    "AuditLog",
    "Base",
    "Branch",
    "CenterSetting",
    "Certificate",
    "CoinTransaction",
    "Course",
    "CourseModule",
    "Group",
    "GroupStudent",
    "Invoice",
    "Lead",
    "LeadEvent",
    "Lesson",
    "LessonMaterial",
    "LessonProgress",
    "LessonRelease",
    "LoginHistory",
    "MediaFile",
    "Notification",
    "Payment",
    "Permission",
    "Quiz",
    "QuizAttempt",
    "QuizQuestion",
    "Redemption",
    "RefreshToken",
    "Reward",
    "Role",
    "RolePermission",
    "Submission",
    "SubmissionFile",
    "User",
    "UserPermission",
]

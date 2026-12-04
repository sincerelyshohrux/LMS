"""Permission registry (source of truth) and default role templates.

Synced to the database by `python -m app.cli sync-permissions`.
"""

from dataclasses import dataclass

from app.modules.access.models import DataScope, UserType


@dataclass(frozen=True)
class PermissionDef:
    code: str
    category: str
    description: str  # Uzbek, shown in the admin UI
    is_dangerous: bool = False


PERMISSIONS: tuple[PermissionDef, ...] = (
    # Students
    PermissionDef("student.view", "students", "O'quvchilarni ko'rish"),
    PermissionDef("student.create", "students", "O'quvchi qo'shish"),
    PermissionDef("student.update", "students", "O'quvchi ma'lumotlarini tahrirlash"),
    PermissionDef("student.deactivate", "students", "O'quvchini faolsizlantirish", True),
    PermissionDef("student.reset_password", "students", "O'quvchi parolini tiklash", True),
    # Staff
    PermissionDef("staff.view", "staff", "Xodimlarni ko'rish"),
    PermissionDef("staff.create", "staff", "Xodim qo'shish", True),
    PermissionDef("staff.update", "staff", "Xodim ma'lumotlarini tahrirlash"),
    PermissionDef("staff.deactivate", "staff", "Xodimni faolsizlantirish", True),
    PermissionDef("staff.reset_password", "staff", "Xodim parolini tiklash", True),
    PermissionDef("staff.manage_permissions", "staff", "Xodim ruxsatlarini boshqarish", True),
    # Branches
    PermissionDef("branch.view", "branches", "Filiallarni ko'rish"),
    PermissionDef("branch.manage", "branches", "Filiallarni boshqarish", True),
    # Roles
    PermissionDef("role.view", "roles", "Rollarni ko'rish"),
    PermissionDef("role.manage", "roles", "Rol shablonlarini boshqarish", True),
    # Academics
    PermissionDef("course.view", "academics", "Kurslarni ko'rish"),
    PermissionDef("course.manage", "academics", "Kurslarni boshqarish"),
    PermissionDef("lesson.manage", "academics", "Darslarni boshqarish"),
    PermissionDef("lesson.release", "academics", "Darsni guruhga ochish"),
    PermissionDef("media.upload", "academics", "Fayl va video yuklash"),
    PermissionDef("group.view", "groups", "Guruhlarni ko'rish"),
    PermissionDef("group.manage", "groups", "Guruhlarni boshqarish"),
    PermissionDef("group.manage_members", "groups", "Guruh a'zolarini boshqarish"),
    # Assignments and attendance
    PermissionDef("assignment.manage", "assignments", "Topshiriqlarni boshqarish"),
    PermissionDef("submission.grade", "assignments", "Topshiriqlarni baholash"),
    PermissionDef("quiz.manage", "assignments", "Testlarni boshqarish"),
    PermissionDef("attendance.mark", "attendance", "Davomat qilish"),
    PermissionDef(
        "attendance.edit_past", "attendance", "O'tgan kunlar davomatini tahrirlash", True
    ),
    # Payments
    PermissionDef("payment.view", "payments", "To'lovlarni ko'rish"),
    PermissionDef("payment.create", "payments", "To'lov qabul qilish"),
    PermissionDef("invoice.manage", "payments", "Hisoblar va chegirmalarni boshqarish"),
    PermissionDef("payment.void", "payments", "To'lovni bekor qilish", True),
    # Coins and rewards
    PermissionDef("coin.award", "rewards", "O'quvchilarga coin berish"),
    PermissionDef("reward.manage", "rewards", "Sovg'alar va coin tizimini boshqarish", True),
    # Leads and certificates
    PermissionDef("lead.view", "leads", "Arizalarni ko'rish"),
    PermissionDef("lead.manage", "leads", "Arizalarni boshqarish"),
    PermissionDef("certificate.manage", "certificates", "Sertifikat berish va bekor qilish"),
    # Monitoring
    PermissionDef("audit.view", "monitoring", "Audit jurnalini ko'rish", True),
    PermissionDef("dashboard.view", "monitoring", "Boshqaruv panelini ko'rish"),
)

ALL_CODES: frozenset[str] = frozenset(p.code for p in PERMISSIONS)
DANGEROUS_CODES: frozenset[str] = frozenset(p.code for p in PERMISSIONS if p.is_dangerous)


@dataclass(frozen=True)
class RoleTemplate:
    name: str
    description: str
    user_type: UserType
    data_scope: DataScope
    permissions: frozenset[str]
    # System roles are immutable: their permissions are re-applied on every sync.
    is_system: bool


OWNER_ROLE = "Owner"
STUDENT_ROLE = "Student"

_TEACHER = frozenset(
    {
        "student.view",
        "group.view",
        "course.view",
        "lesson.manage",
        "lesson.release",
        "media.upload",
        "assignment.manage",
        "submission.grade",
        "quiz.manage",
        "attendance.mark",
        "coin.award",
    }
)

_ADMIN = _TEACHER | frozenset(
    {
        "student.create",
        "student.update",
        "student.deactivate",
        "student.reset_password",
        "staff.view",
        "staff.create",
        "staff.update",
        "staff.deactivate",
        "staff.reset_password",
        "branch.view",
        "role.view",
        "course.manage",
        "group.manage",
        "group.manage_members",
        "attendance.edit_past",
        "payment.view",
        "payment.create",
        "invoice.manage",
        # Admins monitor logins and actions of their branch (owner activity stays hidden).
        "audit.view",
        "dashboard.view",
        "reward.manage",
        "lead.view",
        "lead.manage",
        "certificate.manage",
    }
)

# Head administrator: manages the whole center (all branches) and creates branches.
# Still cannot manage permissions or role templates - that stays with the owner.
_HEAD_ADMIN = _ADMIN | frozenset({"branch.manage", "payment.void"})

HEAD_ADMIN_ROLE = "Head Administrator"

ROLE_TEMPLATES: tuple[RoleTemplate, ...] = (
    RoleTemplate(
        OWNER_ROLE,
        "Markaz egasi: barcha ruxsatlar",
        UserType.OWNER,
        DataScope.ALL,
        ALL_CODES,
        is_system=True,
    ),
    RoleTemplate(
        HEAD_ADMIN_ROLE,
        "Bosh administrator: barcha filiallar, filial yaratish",
        UserType.STAFF,
        DataScope.ALL,
        _HEAD_ADMIN,
        is_system=False,
    ),
    RoleTemplate(
        "Administrator",
        "Filial administratori",
        UserType.STAFF,
        DataScope.BRANCH,
        _ADMIN,
        is_system=False,
    ),
    RoleTemplate(
        "Teacher",
        "O'qituvchi",
        UserType.STAFF,
        DataScope.OWN_GROUPS,
        _TEACHER,
        is_system=False,
    ),
    RoleTemplate(
        STUDENT_ROLE,
        "O'quvchi",
        UserType.STUDENT,
        DataScope.SELF,
        frozenset(),
        is_system=True,
    ),
)

if not all(t.permissions <= ALL_CODES for t in ROLE_TEMPLATES):
    raise RuntimeError("Role template references an unknown permission")

"""Permission resolution, cache invalidation, anti-escalation, data scope, owner protection."""

import uuid

from httpx import AsyncClient

from app.modules.access.models import UserType
from tests.conftest import Actors, MakeUser, bearer, login


async def _perms(client: AsyncClient, token: str) -> set[str]:
    return set((await client.get("/api/v1/auth/me", headers=bearer(token))).json()["permissions"])


async def _role_id(client: AsyncClient, token: str, name: str) -> str:
    roles = (await client.get("/api/v1/roles", headers=bearer(token))).json()
    return str(next(r["id"] for r in roles if r["name"] == name))


async def test_template_plus_grant_minus_deny(client: AsyncClient, actors: Actors) -> None:
    before = await _perms(client, actors.teacher)
    assert "attendance.mark" in before and "student.create" not in before

    r = await client.put(
        f"/api/v1/staff/{actors.teacher_user.id}/permissions",
        headers=bearer(actors.owner),
        json={
            "overrides": [
                {"code": "student.create", "effect": "grant"},
                {"code": "attendance.mark", "effect": "deny"},
            ]
        },
    )
    assert r.status_code == 200, r.text
    assert "student.create" in r.json()["effective"]

    # Takes effect immediately for the existing token (cache invalidated).
    after = await _perms(client, actors.teacher)
    assert after == (before | {"student.create"}) - {"attendance.mark"}


async def test_role_template_edit_applies_immediately(client: AsyncClient, actors: Actors) -> None:
    assert "group.manage" not in await _perms(client, actors.teacher)  # warms the cache
    role_id = await _role_id(client, actors.owner, "Teacher")
    role = (await client.get(f"/api/v1/roles/{role_id}", headers=bearer(actors.owner))).json()
    r = await client.patch(
        f"/api/v1/roles/{role_id}",
        headers=bearer(actors.owner),
        json={"permissions": [*role["permissions"], "group.manage"]},
    )
    assert r.status_code == 200
    assert "group.manage" in await _perms(client, actors.teacher)


async def test_missing_permission_is_403(client: AsyncClient, actors: Actors) -> None:
    r = await client.get("/api/v1/audit-logs", headers=bearer(actors.teacher))
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "PERMISSION_DENIED"


async def test_only_manage_permissions_holders_can_change_permissions(
    client: AsyncClient, actors: Actors
) -> None:
    r = await client.put(
        f"/api/v1/staff/{actors.teacher_user.id}/permissions",
        headers=bearer(actors.admin),
        json={"overrides": [{"code": "student.create", "effect": "grant"}]},
    )
    assert r.status_code == 403


async def test_cannot_grant_permissions_you_do_not_hold(
    client: AsyncClient, actors: Actors
) -> None:
    # Owner lets the admin manage permissions.
    r = await client.put(
        f"/api/v1/staff/{actors.admin_user.id}/permissions",
        headers=bearer(actors.owner),
        json={"overrides": [{"code": "staff.manage_permissions", "effect": "grant"}]},
    )
    assert r.status_code == 200

    # Admin can hand out something they hold...
    ok = await client.put(
        f"/api/v1/staff/{actors.teacher_user.id}/permissions",
        headers=bearer(actors.admin),
        json={"overrides": [{"code": "student.create", "effect": "grant"}]},
    )
    assert ok.status_code == 200, ok.text

    # ...but not something they lack.
    escalate = await client.put(
        f"/api/v1/staff/{actors.teacher_user.id}/permissions",
        headers=bearer(actors.admin),
        json={"overrides": [{"code": "role.manage", "effect": "grant"}]},
    )
    assert escalate.status_code == 403
    assert escalate.json()["error"]["code"] == "PERMISSION_ESCALATION"

    # And cannot change their own permissions.
    self_edit = await client.put(
        f"/api/v1/staff/{actors.admin_user.id}/permissions",
        headers=bearer(actors.admin),
        json={"overrides": []},
    )
    assert self_edit.status_code == 403
    assert self_edit.json()["error"]["code"] == "CANNOT_MANAGE_SELF"


async def test_admin_cannot_touch_owner(client: AsyncClient, actors: Actors) -> None:
    # Owner is outside the admin's branch scope, so it is not even visible.
    for path in ("reset-password", "deactivate"):
        r = await client.post(
            f"/api/v1/staff/{actors.owner_user.id}/{path}", headers=bearer(actors.admin)
        )
        assert r.status_code == 404


async def test_admin_cannot_manage_more_privileged_staff(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    await make_user("boss", role="Administrator", user_type=UserType.STAFF, branch_id=branch)
    boss_id = (await client.get("/api/v1/staff?search=boss", headers=bearer(actors.owner))).json()[
        "items"
    ][0]["id"]
    await client.put(
        f"/api/v1/staff/{boss_id}/permissions",
        headers=bearer(actors.owner),
        json={"overrides": [{"code": "role.manage", "effect": "grant"}]},
    )
    r = await client.post(f"/api/v1/staff/{boss_id}/reset-password", headers=bearer(actors.admin))
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "INSUFFICIENT_PRIVILEGES"


async def test_admin_cannot_assign_role_with_permissions_they_lack(
    client: AsyncClient, actors: Actors, branch: uuid.UUID
) -> None:
    role = await client.post(
        "/api/v1/roles",
        headers=bearer(actors.owner),
        json={"name": "Auditor", "permissions": ["role.manage"], "data_scope": "branch"},
    )
    assert role.status_code == 201
    r = await client.post(
        "/api/v1/staff",
        headers=bearer(actors.admin),
        json={"full_name": "X Y", "username": "xyuser", "role_id": role.json()["id"]},
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "PERMISSION_ESCALATION"


async def test_owner_and_student_roles_are_protected(client: AsyncClient, actors: Actors) -> None:
    owner_role = await _role_id(client, actors.owner, "Owner")
    r = await client.patch(
        f"/api/v1/roles/{owner_role}", headers=bearer(actors.owner), json={"permissions": []}
    )
    assert r.json()["error"]["code"] == "SYSTEM_ROLE_IMMUTABLE"

    staff_with_owner_role = await client.post(
        "/api/v1/staff",
        headers=bearer(actors.owner),
        json={
            "full_name": "Fake Owner",
            "username": "fake",
            "role_id": owner_role,
            "branch_id": str(actors.admin_user.branch_id),
        },
    )
    assert staff_with_owner_role.json()["error"]["code"] == "ROLE_USER_TYPE_MISMATCH"


async def test_students_cannot_get_permission_overrides(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    student = await make_user("stud", role="Student", user_type=UserType.STUDENT, branch_id=branch)
    r = await client.put(
        f"/api/v1/staff/{student.id}/permissions",
        headers=bearer(actors.owner),
        json={"overrides": [{"code": "student.view", "effect": "grant"}]},
    )
    assert r.status_code == 404  # students are not staff


async def test_last_owner_cannot_be_deactivated(client: AsyncClient, actors: Actors) -> None:
    r = await client.post(
        f"/api/v1/staff/{actors.owner_user.id}/deactivate", headers=bearer(actors.owner)
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "LAST_OWNER"


async def test_branch_scope(
    client: AsyncClient,
    actors: Actors,
    make_user: MakeUser,
    branch: uuid.UUID,
    other_branch: uuid.UUID,
) -> None:
    mine = await make_user("s1", role="Student", user_type=UserType.STUDENT, branch_id=branch)
    theirs = await make_user(
        "s2", role="Student", user_type=UserType.STUDENT, branch_id=other_branch
    )

    listing = (await client.get("/api/v1/students", headers=bearer(actors.admin))).json()
    assert [s["username"] for s in listing["items"]] == ["s1"]
    assert listing["total"] == 1

    assert (
        await client.get(f"/api/v1/students/{mine.id}", headers=bearer(actors.admin))
    ).status_code == 200
    hidden = await client.get(f"/api/v1/students/{theirs.id}", headers=bearer(actors.admin))
    assert hidden.status_code == 404
    assert hidden.json()["error"]["code"] == "STUDENT_NOT_FOUND"

    # Admin cannot create a student in another branch.
    r = await client.post(
        "/api/v1/students",
        headers=bearer(actors.admin),
        json={"full_name": "Out Of Scope", "username": "oos", "branch_id": str(other_branch)},
    )
    assert r.status_code == 403

    # Owner sees everyone.
    owner_list = (await client.get("/api/v1/students", headers=bearer(actors.owner))).json()
    assert owner_list["total"] == 2


async def test_teacher_sees_no_students_until_groups_exist(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    await make_user("s1", role="Student", user_type=UserType.STUDENT, branch_id=branch)
    r = await client.get("/api/v1/students", headers=bearer(actors.teacher))
    assert r.status_code == 200
    assert r.json()["total"] == 0


async def test_student_has_no_staff_access(
    client: AsyncClient, make_user: MakeUser, branch: uuid.UUID
) -> None:
    await make_user("stud", role="Student", user_type=UserType.STUDENT, branch_id=branch)
    token = await login(client, "stud")
    me = (await client.get("/api/v1/auth/me", headers=bearer(token))).json()
    assert me["permissions"] == [] and me["data_scope"] == "self"
    assert (await client.get("/api/v1/students", headers=bearer(token))).status_code == 403

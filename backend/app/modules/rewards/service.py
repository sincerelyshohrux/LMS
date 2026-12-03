"""Coins and the rewards shop (see models.py for the rules).

Every balance change locks the student's users row first, so two requests can never spend
the same coins; a redemption also locks the reward row for its stock.
"""

import uuid
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import diff, record_audit
from app.core.config import get_settings
from app.core.errors import BadRequest, Conflict, Forbidden, NotFound
from app.core.pagination import PageParams, paginate
from app.core.permissions import Principal
from app.core.scope import can_access_group, can_access_user, user_scope_condition
from app.modules.academics.groups import assert_student, get_group
from app.modules.academics.models import Group, GroupStatus, GroupStudent, MembershipStatus
from app.modules.academics.schemas import PersonBrief
from app.modules.media.models import MediaFile, MediaPurpose, MediaStatus
from app.modules.media.storage import get_storage
from app.modules.notifications.models import NotificationKind
from app.modules.notifications.service import notify, staff_with
from app.modules.rewards.models import (
    CenterSetting,
    CoinKind,
    CoinTransaction,
    Redemption,
    RedemptionStatus,
    Reward,
)
from app.modules.rewards.schemas import (
    CoinAward,
    CoinTxOut,
    DecisionIn,
    GroupCoins,
    MemberCoins,
    MyCoins,
    RedemptionOut,
    RedemptionStatusLiteral,
    RejectIn,
    RewardCreate,
    RewardOut,
    RewardSettings,
    RewardUpdate,
)
from app.modules.users.models import User

ENABLED_KEY = "coins_enabled"

# ---------------------------------------------------------------------------
# On / off
# ---------------------------------------------------------------------------


async def is_enabled(session: AsyncSession) -> bool:
    setting = await session.get(CenterSetting, ENABLED_KEY)
    return bool(setting and setting.value is True)


async def require_enabled(session: AsyncSession) -> None:
    if not await is_enabled(session):
        raise Forbidden("COINS_DISABLED", "The coin system is switched off")


async def get_reward_settings(session: AsyncSession) -> RewardSettings:
    return RewardSettings(enabled=await is_enabled(session))


async def set_reward_settings(
    session: AsyncSession, principal: Principal, data: RewardSettings
) -> RewardSettings:
    before = await is_enabled(session)
    await session.execute(
        insert(CenterSetting)
        .values(key=ENABLED_KEY, value=data.enabled, updated_by=principal.id)
        .on_conflict_do_update(
            index_elements=[CenterSetting.key],
            set_={"value": data.enabled, "updated_by": principal.id, "updated_at": func.now()},
        )
    )
    if before != data.enabled:
        record_audit(
            session,
            actor_id=principal.id,
            action="rewards.enable" if data.enabled else "rewards.disable",
            entity_type="center_setting",
            entity_id=ENABLED_KEY,
            changes={"before": {"enabled": before}, "after": {"enabled": data.enabled}},
        )
    await session.commit()
    return data


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


async def _lock_student(session: AsyncSession, student_id: uuid.UUID) -> User:
    student = await session.scalar(select(User).where(User.id == student_id).with_for_update())
    if student is None or not student.is_student:
        raise NotFound("STUDENT_NOT_FOUND", "Student not found")
    return student


async def balance_of(session: AsyncSession, student_id: uuid.UUID) -> int:
    total = await session.scalar(
        select(func.coalesce(func.sum(CoinTransaction.amount), 0)).where(
            CoinTransaction.student_id == student_id
        )
    )
    return int(total or 0)


async def _balances(session: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not ids:
        return {}
    rows = await session.execute(
        select(CoinTransaction.student_id, func.sum(CoinTransaction.amount))
        .where(CoinTransaction.student_id.in_(list(ids)))
        .group_by(CoinTransaction.student_id)
    )
    return {sid: int(total) for sid, total in rows.all()}


async def _people(session: AsyncSession, ids: Iterable[uuid.UUID | None]) -> dict[uuid.UUID, User]:
    real = {i for i in ids if i is not None}
    if not real:
        return {}
    return {u.id: u for u in await session.scalars(select(User).where(User.id.in_(real)))}


def _brief(people: dict[uuid.UUID, User], uid: uuid.UUID | None) -> PersonBrief | None:
    user = people.get(uid) if uid else None
    return PersonBrief.model_validate(user) if user else None


async def _image_urls(
    session: AsyncSession, ids: Iterable[uuid.UUID | None]
) -> dict[uuid.UUID, str]:
    real = {i for i in ids if i is not None}
    if not real:
        return {}
    storage = get_storage()
    ttl = get_settings().media_download_url_ttl_seconds
    files = await session.scalars(select(MediaFile).where(MediaFile.id.in_(real)))
    return {
        f.id: storage.presign_get(
            f.key, content_type=f.mime_type, disposition="inline", expires=ttl
        )
        for f in files
    }


async def _tx_outs(session: AsyncSession, txs: Sequence[CoinTransaction]) -> list[CoinTxOut]:
    if not txs:
        return []
    people = await _people(session, [*(t.student_id for t in txs), *(t.created_by for t in txs)])
    revoked = set(
        await session.scalars(
            select(CoinTransaction.revokes_id).where(
                CoinTransaction.revokes_id.in_([t.id for t in txs])
            )
        )
    )
    titles: dict[uuid.UUID, str] = {}
    redemption_ids = {t.redemption_id for t in txs if t.redemption_id}
    if redemption_ids:
        rows = await session.execute(
            select(Redemption.id, Reward.title)
            .join(Reward, Reward.id == Redemption.reward_id)
            .where(Redemption.id.in_(redemption_ids))
        )
        titles = {rid: title for rid, title in rows.all()}
    return [
        CoinTxOut(
            id=t.id,
            student=_brief(people, t.student_id),
            amount=t.amount,
            kind=t.kind,
            reason=t.reason,
            note=t.note,
            group_id=t.group_id,
            created_by=_brief(people, t.created_by),
            created_at=t.created_at,
            revoked=t.id in revoked,
            reward_title=titles.get(t.redemption_id) if t.redemption_id else None,
            auto=t.source is not None,
        )
        for t in txs
    ]


# ---------------------------------------------------------------------------
# Coins (teachers)
# ---------------------------------------------------------------------------


async def group_coins(
    session: AsyncSession, principal: Principal, group_id: uuid.UUID
) -> GroupCoins:
    await require_enabled(session)
    group = await get_group(session, principal, group_id)
    rows = (
        await session.execute(
            select(User)
            .join(GroupStudent, GroupStudent.student_id == User.id)
            .where(GroupStudent.group_id == group.id, GroupStudent.status != MembershipStatus.LEFT)
            .order_by(User.full_name)
        )
    ).scalars()
    students = list(rows)
    balances = await _balances(session, [s.id for s in students])
    earned_rows = await session.execute(
        select(CoinTransaction.student_id, func.sum(CoinTransaction.amount))
        .where(
            CoinTransaction.group_id == group.id,
            CoinTransaction.kind.in_([CoinKind.AWARD, CoinKind.REVOKE]),
        )
        .group_by(CoinTransaction.student_id)
    )
    earned = {sid: int(total) for sid, total in earned_rows.all()}
    recent = list(
        await session.scalars(
            select(CoinTransaction)
            .where(CoinTransaction.group_id == group.id)
            .order_by(CoinTransaction.created_at.desc(), CoinTransaction.id)
            .limit(30)
        )
    )
    return GroupCoins(
        members=[
            MemberCoins(
                student=PersonBrief.model_validate(s),
                balance=balances.get(s.id, 0),
                earned_in_group=earned.get(s.id, 0),
            )
            for s in students
        ],
        recent=await _tx_outs(session, recent),
    )


async def award(
    session: AsyncSession, principal: Principal, group_id: uuid.UUID, data: CoinAward
) -> CoinTxOut:
    await require_enabled(session)
    group = await get_group(session, principal, group_id)
    if group.status not in (GroupStatus.PLANNED, GroupStatus.ACTIVE):
        raise Conflict("GROUP_CLOSED", "The group is closed")
    member = await session.scalar(
        select(GroupStudent).where(
            GroupStudent.group_id == group.id,
            GroupStudent.student_id == data.student_id,
            GroupStudent.status == MembershipStatus.ACTIVE,
        )
    )
    if member is None:
        raise BadRequest("STUDENT_NOT_IN_GROUP", "The student is not an active member")
    student = await _lock_student(session, data.student_id)
    tx = CoinTransaction(
        student_id=student.id,
        amount=data.amount,
        kind=CoinKind.AWARD,
        reason=data.reason,
        note=data.note,
        group_id=group.id,
        created_by=principal.id,
    )
    session.add(tx)
    await session.flush()
    record_audit(
        session,
        actor_id=principal.id,
        action="coin.award",
        entity_type="coin_transaction",
        entity_id=tx.id,
        branch_id=group.branch_id,
        changes={
            "student_id": str(student.id),
            "group_id": str(group.id),
            "amount": data.amount,
            "reason": data.reason,
        },
    )
    notify(
        session,
        [student.id],
        NotificationKind.COIN_AWARDED,
        {"amount": data.amount, "reason": data.reason, "group": group.name},
        "/cabinet/rewards",
    )
    await session.commit()
    await session.refresh(tx)
    return (await _tx_outs(session, [tx]))[0]


async def revoke(session: AsyncSession, principal: Principal, tx_id: uuid.UUID) -> CoinTxOut:
    """Take an award back. Its giver may do it, and so may whoever manages rewards."""
    await require_enabled(session)
    tx = await session.get(CoinTransaction, tx_id)
    group = await session.get(Group, tx.group_id) if tx and tx.group_id else None
    if (
        tx is None
        or tx.kind != CoinKind.AWARD
        or group is None
        or not can_access_group(principal, group)
    ):
        raise NotFound("COIN_TX_NOT_FOUND", "Coin award not found")
    if tx.created_by != principal.id and not principal.has("reward.manage"):
        raise Forbidden("PERMISSION_DENIED", "Only the giver can take this award back")
    await _lock_student(session, tx.student_id)
    if await session.scalar(select(CoinTransaction.id).where(CoinTransaction.revokes_id == tx.id)):
        raise Conflict("ALREADY_REVOKED", "This award was already taken back")
    if await balance_of(session, tx.student_id) < tx.amount:
        raise Conflict("COINS_ALREADY_SPENT", "The student already spent these coins")
    back = CoinTransaction(
        student_id=tx.student_id,
        amount=-tx.amount,
        kind=CoinKind.REVOKE,
        group_id=tx.group_id,
        revokes_id=tx.id,
        created_by=principal.id,
    )
    session.add(back)
    await session.flush()
    record_audit(
        session,
        actor_id=principal.id,
        action="coin.revoke",
        entity_type="coin_transaction",
        entity_id=tx.id,
        branch_id=group.branch_id,
        changes={"student_id": str(tx.student_id), "amount": tx.amount},
    )
    await session.commit()
    await session.refresh(back)
    return (await _tx_outs(session, [back]))[0]


# ---------------------------------------------------------------------------
# Rewards (shop)
# ---------------------------------------------------------------------------


async def _reward_outs(session: AsyncSession, rewards: Sequence[Reward]) -> list[RewardOut]:
    urls = await _image_urls(session, [r.image_id for r in rewards])
    return [
        RewardOut(
            id=r.id,
            title=r.title,
            description=r.description,
            price=r.price,
            stock=r.stock,
            is_active=r.is_active,
            image_id=r.image_id,
            image_url=urls.get(r.image_id) if r.image_id else None,
            created_at=r.created_at,
        )
        for r in rewards
    ]


async def list_rewards(session: AsyncSession, principal: Principal) -> list[RewardOut]:
    manager = principal.has("reward.manage")
    # Managers prepare the shop before switching the feature on.
    if not manager:
        await require_enabled(session)
    stmt = select(Reward).order_by(Reward.is_active.desc(), Reward.price, Reward.title)
    if not manager:
        stmt = stmt.where(Reward.is_active.is_(True))
    return await _reward_outs(session, list(await session.scalars(stmt)))


async def _check_image(session: AsyncSession, principal: Principal, image_id: uuid.UUID) -> None:
    media = await session.get(MediaFile, image_id)
    if media is None or media.status != MediaStatus.READY:
        raise NotFound("MEDIA_NOT_FOUND", "File not found")
    if media.purpose != MediaPurpose.REWARD_IMAGE:
        raise BadRequest("MEDIA_WRONG_PURPOSE", "This file cannot be used here")


def _reward_snapshot(r: Reward) -> dict[str, Any]:
    return {
        "title": r.title,
        "price": r.price,
        "stock": r.stock,
        "is_active": r.is_active,
        "image_id": str(r.image_id) if r.image_id else None,
    }


async def create_reward(
    session: AsyncSession, principal: Principal, data: RewardCreate
) -> RewardOut:
    if data.image_id:
        await _check_image(session, principal, data.image_id)
    reward = Reward(**data.model_dump(), created_by=principal.id)
    session.add(reward)
    await session.flush()
    record_audit(
        session,
        actor_id=principal.id,
        action="reward.create",
        entity_type="reward",
        entity_id=reward.id,
        changes={"after": _reward_snapshot(reward)},
    )
    await session.commit()
    await session.refresh(reward)
    return (await _reward_outs(session, [reward]))[0]


async def update_reward(
    session: AsyncSession, principal: Principal, reward_id: uuid.UUID, data: RewardUpdate
) -> RewardOut:
    reward = await session.scalar(select(Reward).where(Reward.id == reward_id).with_for_update())
    if reward is None:
        raise NotFound("REWARD_NOT_FOUND", "Reward not found")
    before = _reward_snapshot(reward)
    values = data.model_dump(exclude_unset=True)
    for key in ("title", "price", "is_active", "description"):
        if values.get(key, ...) is None:
            values.pop(key)  # these cannot be cleared
    if values.get("image_id"):
        await _check_image(session, principal, values["image_id"])
    for key, value in values.items():
        setattr(reward, key, value)
    after = _reward_snapshot(reward)
    if before != after or "description" in values:
        record_audit(
            session,
            actor_id=principal.id,
            action="reward.update",
            entity_type="reward",
            entity_id=reward.id,
            changes=diff(before, after),
        )
    await session.commit()
    await session.refresh(reward)
    return (await _reward_outs(session, [reward]))[0]


# ---------------------------------------------------------------------------
# Redemptions
# ---------------------------------------------------------------------------


async def _redemption_outs(
    session: AsyncSession, items: Sequence[Redemption], *, with_balance: bool
) -> list[RedemptionOut]:
    if not items:
        return []
    rewards = {
        r.id: r
        for r in await session.scalars(
            select(Reward).where(Reward.id.in_({i.reward_id for i in items}))
        )
    }
    urls = await _image_urls(session, [r.image_id for r in rewards.values()])
    people = await _people(
        session, [*(i.student_id for i in items), *(i.decided_by for i in items)]
    )
    balances = await _balances(session, [i.student_id for i in items]) if with_balance else {}
    outs = []
    for i in items:
        reward = rewards[i.reward_id]
        outs.append(
            RedemptionOut(
                id=i.id,
                student=_brief(people, i.student_id),
                reward_id=reward.id,
                reward_title=reward.title,
                image_url=urls.get(reward.image_id) if reward.image_id else None,
                price=i.price,
                status=i.status,
                note=i.note,
                decided_by=_brief(people, i.decided_by),
                decided_at=i.decided_at,
                created_at=i.created_at,
                student_balance=balances.get(i.student_id, 0) if with_balance else None,
            )
        )
    return outs


async def redeem(
    session: AsyncSession, principal: Principal, reward_id: uuid.UUID
) -> RedemptionOut:
    student = assert_student(principal)
    await require_enabled(session)
    reward = await session.scalar(select(Reward).where(Reward.id == reward_id).with_for_update())
    if reward is None or not reward.is_active:
        raise NotFound("REWARD_NOT_FOUND", "Reward not found")
    if reward.stock is not None and reward.stock <= 0:
        raise Conflict("OUT_OF_STOCK", "This prize is out of stock")
    await _lock_student(session, student.id)
    balance = await balance_of(session, student.id)
    if balance < reward.price:
        raise BadRequest(
            "NOT_ENOUGH_COINS",
            "Not enough coins",
            details={"balance": balance, "price": reward.price},
        )
    redemption = Redemption(student_id=student.id, reward_id=reward.id, price=reward.price)
    session.add(redemption)
    await session.flush()
    session.add(
        CoinTransaction(
            student_id=student.id,
            amount=-reward.price,
            kind=CoinKind.REDEEM,
            redemption_id=redemption.id,
            created_by=student.id,
        )
    )
    if reward.stock is not None:
        reward.stock -= 1
    record_audit(
        session,
        actor_id=student.id,
        action="reward.redeem",
        entity_type="reward_redemption",
        entity_id=redemption.id,
        branch_id=student.branch_id,
        changes={"reward_id": str(reward.id), "title": reward.title, "price": reward.price},
    )
    notify(
        session,
        await staff_with(session, "reward.manage", student.branch_id),
        NotificationKind.REDEMPTION_NEW,
        {"student": student.full_name, "reward": reward.title},
        "/rewards",
    )
    await session.commit()
    await session.refresh(redemption)
    return (await _redemption_outs(session, [redemption], with_balance=False))[0]


async def _close(
    session: AsyncSession,
    redemption: Redemption,
    actor: User,
    status: RedemptionStatus,
    note: str | None,
) -> None:
    """Finish a pending request; rejected and cancelled ones give coins and stock back."""
    if redemption.status != RedemptionStatus.PENDING:
        raise Conflict("REDEMPTION_DECIDED", "This request was already handled")
    redemption.status = status
    redemption.note = note
    redemption.decided_by = actor.id
    redemption.decided_at = datetime.now(UTC)
    if status in (RedemptionStatus.REJECTED, RedemptionStatus.CANCELLED):
        await _lock_student(session, redemption.student_id)
        session.add(
            CoinTransaction(
                student_id=redemption.student_id,
                amount=redemption.price,
                kind=CoinKind.REFUND,
                redemption_id=redemption.id,
                created_by=actor.id,
            )
        )
        reward = await session.scalar(
            select(Reward).where(Reward.id == redemption.reward_id).with_for_update()
        )
        if reward is not None and reward.stock is not None:
            reward.stock += 1
    student = await session.get(User, redemption.student_id)
    record_audit(
        session,
        actor_id=actor.id,
        action=f"reward.{status.value}",
        entity_type="reward_redemption",
        entity_id=redemption.id,
        branch_id=student.branch_id if student else None,
        changes={"price": redemption.price, "note": note},
    )
    if status in (RedemptionStatus.ISSUED, RedemptionStatus.REJECTED):
        reward_title = await session.scalar(
            select(Reward.title).where(Reward.id == redemption.reward_id)
        )
        notify(
            session,
            [redemption.student_id],
            NotificationKind.REWARD_ISSUED
            if status == RedemptionStatus.ISSUED
            else NotificationKind.REWARD_REJECTED,
            {"reward": reward_title, "note": note},
            "/cabinet/rewards",
        )
    await session.commit()
    await session.refresh(redemption)


async def cancel_my_redemption(
    session: AsyncSession, principal: Principal, redemption_id: uuid.UUID
) -> RedemptionOut:
    student = assert_student(principal)
    await require_enabled(session)
    redemption = await session.scalar(
        select(Redemption)
        .where(Redemption.id == redemption_id, Redemption.student_id == student.id)
        .with_for_update()
    )
    if redemption is None:
        raise NotFound("REDEMPTION_NOT_FOUND", "Request not found")
    await _close(session, redemption, student, RedemptionStatus.CANCELLED, None)
    return (await _redemption_outs(session, [redemption], with_balance=False))[0]


async def _scoped_redemption(
    session: AsyncSession, principal: Principal, redemption_id: uuid.UUID
) -> Redemption:
    redemption = await session.scalar(
        select(Redemption).where(Redemption.id == redemption_id).with_for_update()
    )
    student = await session.get(User, redemption.student_id) if redemption else None
    if (
        redemption is None
        or student is None
        or not await can_access_user(session, principal, student)
    ):
        raise NotFound("REDEMPTION_NOT_FOUND", "Request not found")
    return redemption


async def decide(
    session: AsyncSession,
    principal: Principal,
    redemption_id: uuid.UUID,
    status: RedemptionStatus,
    data: DecisionIn | RejectIn,
) -> RedemptionOut:
    await require_enabled(session)
    redemption = await _scoped_redemption(session, principal, redemption_id)
    await _close(session, redemption, principal.user, status, data.note)
    return (await _redemption_outs(session, [redemption], with_balance=True))[0]


async def list_redemptions(
    session: AsyncSession,
    principal: Principal,
    status: RedemptionStatusLiteral | None,
    params: PageParams,
) -> tuple[list[RedemptionOut], int]:
    stmt = (
        select(Redemption)
        .join(User, User.id == Redemption.student_id)
        .where(user_scope_condition(principal))
        # Waiting requests first (oldest first), then the history (newest first).
        .order_by(
            case((Redemption.status == RedemptionStatus.PENDING, 0), else_=1),
            case(
                (Redemption.status == RedemptionStatus.PENDING, Redemption.created_at),
            ).asc(),
            Redemption.created_at.desc(),
            Redemption.id,
        )
    )
    if status is not None:
        stmt = stmt.where(Redemption.status == status)
    items, total = await paginate(session, stmt, params)
    return await _redemption_outs(session, items, with_balance=True), total


async def my_coins(session: AsyncSession, principal: Principal) -> MyCoins:
    student = assert_student(principal)
    await require_enabled(session)
    txs = list(
        await session.scalars(
            select(CoinTransaction)
            .where(CoinTransaction.student_id == student.id)
            .order_by(CoinTransaction.created_at.desc(), CoinTransaction.id)
            .limit(100)
        )
    )
    outs = await _tx_outs(session, txs)
    # Students see who rewarded them but not which staff member handled a refund.
    outs = [o.model_copy(update={"student": None}) for o in outs]
    redemptions = list(
        await session.scalars(
            select(Redemption)
            .where(Redemption.student_id == student.id)
            .order_by(Redemption.created_at.desc())
            .limit(50)
        )
    )
    red_outs = [
        r.model_copy(update={"decided_by": None, "student": None})
        for r in await _redemption_outs(session, redemptions, with_balance=False)
    ]
    return MyCoins(
        balance=await balance_of(session, student.id), transactions=outs, redemptions=red_outs
    )

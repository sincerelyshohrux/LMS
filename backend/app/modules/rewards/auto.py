"""Automatic coins: rules staff set once, given by the system as students do the work.

- Attendance: a student marked present (on time; "late" does not count) earns `attendance`
  coins for that lesson day. Changing the mark away from present takes them back.
- Homework: a graded submission scoring at least `homework_percent`% of the maximum earns
  `homework` coins once per assignment; grading a later version lower takes them back.
- Quizzes: a finished attempt scoring at least `quiz_percent`% earns `quiz` coins once per
  quiz. Quiz coins are never taken back (the best attempt only goes up).
- Each automatic award carries a `source` key and is given at most once while it stands;
  an award that was taken back may be earned again. Coins already spent are not taken back.
- Nothing happens while the coin system is off, a rule's amount is 0, or the group is closed.
  The caller commits.
"""

import uuid

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.audit import diff, record_audit
from app.core.permissions import Principal
from app.modules.academics.models import OPEN_GROUP_STATUSES, Group
from app.modules.notifications.models import NotificationKind
from app.modules.notifications.service import notify
from app.modules.rewards.models import CenterSetting, CoinKind, CoinReason, CoinTransaction
from app.modules.rewards.schemas import AutoCoinRules
from app.modules.rewards.service import _lock_student, balance_of, is_enabled

RULES_KEY = "auto_coins"


async def get_rules(session: AsyncSession) -> AutoCoinRules:
    setting = await session.get(CenterSetting, RULES_KEY)
    if setting is None or not isinstance(setting.value, dict):
        return AutoCoinRules()
    return AutoCoinRules.model_validate(setting.value)


async def set_rules(
    session: AsyncSession, principal: Principal, data: AutoCoinRules
) -> AutoCoinRules:
    before = await get_rules(session)
    value = data.model_dump()
    await session.execute(
        insert(CenterSetting)
        .values(key=RULES_KEY, value=value, updated_by=principal.id)
        .on_conflict_do_update(
            index_elements=[CenterSetting.key],
            set_={"value": value, "updated_by": principal.id, "updated_at": func.now()},
        )
    )
    changes = diff(before.model_dump(), value)
    if changes["after"]:
        record_audit(
            session,
            actor_id=principal.id,
            action="rewards.auto_rules",
            entity_type="center_setting",
            entity_id=RULES_KEY,
            changes=changes,
        )
    await session.commit()
    return data


async def active_rules(session: AsyncSession, group: Group) -> AutoCoinRules | None:
    """The rules to apply in this group now, or None when nothing may be given."""
    if group.status not in OPEN_GROUP_STATUSES or not await is_enabled(session):
        return None
    return await get_rules(session)


async def _live_award(session: AsyncSession, source: str) -> CoinTransaction | None:
    back = aliased(CoinTransaction)
    return await session.scalar(
        select(CoinTransaction)
        .outerjoin(back, back.revokes_id == CoinTransaction.id)
        .where(
            CoinTransaction.source == source,
            CoinTransaction.kind == CoinKind.AWARD,
            back.id.is_(None),
        )
        .limit(1)
    )


async def sync(
    session: AsyncSession,
    *,
    group: Group,
    student_id: uuid.UUID,
    source: str,
    reason: CoinReason,
    amount: int,
    earned: bool,
    note: str | None = None,
) -> None:
    """Make the ledger agree with `earned` for one source: give the award or take it back."""
    await _lock_student(session, student_id)
    live = await _live_award(session, source)
    if earned and live is None and amount > 0:
        session.add(
            CoinTransaction(
                student_id=student_id,
                amount=amount,
                kind=CoinKind.AWARD,
                reason=reason,
                note=note[:300] if note else None,
                group_id=group.id,
                source=source,
            )
        )
        notify(
            session,
            [student_id],
            NotificationKind.COIN_AWARDED,
            {"amount": amount, "reason": str(reason), "group": group.name},
            "/cabinet/rewards",
        )
    elif not earned and live is not None:
        if await balance_of(session, student_id) < live.amount:
            return  # already spent: let the student keep the prize
        session.add(
            CoinTransaction(
                student_id=student_id,
                amount=-live.amount,
                kind=CoinKind.REVOKE,
                group_id=live.group_id,
                revokes_id=live.id,
            )
        )
    await session.flush()


def reached(score: int, max_score: int, percent: int) -> bool:
    return max_score > 0 and score * 100 >= percent * max_score

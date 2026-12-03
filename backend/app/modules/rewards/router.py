import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.deps import get_principal
from app.core.pagination import Page, PageParams, page_params
from app.core.permissions import Principal, require_permission
from app.modules.rewards import service
from app.modules.rewards.models import RedemptionStatus
from app.modules.rewards.schemas import (
    CoinAward,
    CoinTxOut,
    DecisionIn,
    GroupCoins,
    MyCoins,
    RedemptionOut,
    RedemptionStatusLiteral,
    RejectIn,
    RewardCreate,
    RewardOut,
    RewardSettings,
    RewardUpdate,
)

rewards_router = APIRouter(tags=["rewards"])


@rewards_router.get("/rewards/settings", response_model=RewardSettings)
async def get_settings(
    _: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> RewardSettings:
    """Whether the coin system is on. Every signed-in user may ask (to show or hide it)."""
    return await service.get_reward_settings(session)


@rewards_router.put("/rewards/settings", response_model=RewardSettings)
async def put_settings(
    data: RewardSettings,
    principal: Principal = Depends(require_permission("reward.manage")),
    session: AsyncSession = Depends(get_session),
) -> RewardSettings:
    return await service.set_reward_settings(session, principal, data)


# --- Coins -------------------------------------------------------------------


@rewards_router.get("/groups/{group_id}/coins", response_model=GroupCoins)
async def group_coins(
    group_id: uuid.UUID,
    principal: Principal = Depends(require_permission("coin.award")),
    session: AsyncSession = Depends(get_session),
) -> GroupCoins:
    return await service.group_coins(session, principal, group_id)


@rewards_router.post(
    "/groups/{group_id}/coins", response_model=CoinTxOut, status_code=status.HTTP_201_CREATED
)
async def award_coins(
    group_id: uuid.UUID,
    data: CoinAward,
    principal: Principal = Depends(require_permission("coin.award")),
    session: AsyncSession = Depends(get_session),
) -> CoinTxOut:
    return await service.award(session, principal, group_id, data)


@rewards_router.post("/coins/{tx_id}/revoke", response_model=CoinTxOut)
async def revoke_coins(
    tx_id: uuid.UUID,
    principal: Principal = Depends(require_permission("coin.award")),
    session: AsyncSession = Depends(get_session),
) -> CoinTxOut:
    return await service.revoke(session, principal, tx_id)


# --- Rewards -----------------------------------------------------------------


@rewards_router.get("/rewards", response_model=list[RewardOut])
async def list_rewards(
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> list[RewardOut]:
    """Active prizes for everyone; reward.manage also sees hidden ones."""
    return await service.list_rewards(session, principal)


@rewards_router.post("/rewards", response_model=RewardOut, status_code=status.HTTP_201_CREATED)
async def create_reward(
    data: RewardCreate,
    principal: Principal = Depends(require_permission("reward.manage")),
    session: AsyncSession = Depends(get_session),
) -> RewardOut:
    return await service.create_reward(session, principal, data)


@rewards_router.patch("/rewards/{reward_id}", response_model=RewardOut)
async def update_reward(
    reward_id: uuid.UUID,
    data: RewardUpdate,
    principal: Principal = Depends(require_permission("reward.manage")),
    session: AsyncSession = Depends(get_session),
) -> RewardOut:
    return await service.update_reward(session, principal, reward_id, data)


# --- Redemptions -------------------------------------------------------------


@rewards_router.get("/redemptions", response_model=Page[RedemptionOut])
async def list_redemptions(
    status: RedemptionStatusLiteral | None = Query(None),
    params: PageParams = Depends(page_params),
    principal: Principal = Depends(require_permission("reward.manage")),
    session: AsyncSession = Depends(get_session),
) -> Page[RedemptionOut]:
    items, total = await service.list_redemptions(session, principal, status, params)
    return Page(items=items, total=total)


@rewards_router.post("/redemptions/{redemption_id}/issue", response_model=RedemptionOut)
async def issue_redemption(
    redemption_id: uuid.UUID,
    data: DecisionIn,
    principal: Principal = Depends(require_permission("reward.manage")),
    session: AsyncSession = Depends(get_session),
) -> RedemptionOut:
    return await service.decide(session, principal, redemption_id, RedemptionStatus.ISSUED, data)


@rewards_router.post("/redemptions/{redemption_id}/reject", response_model=RedemptionOut)
async def reject_redemption(
    redemption_id: uuid.UUID,
    data: RejectIn,
    principal: Principal = Depends(require_permission("reward.manage")),
    session: AsyncSession = Depends(get_session),
) -> RedemptionOut:
    return await service.decide(session, principal, redemption_id, RedemptionStatus.REJECTED, data)


# --- Student cabinet -----------------------------------------------------------


@rewards_router.get("/me/coins", response_model=MyCoins)
async def my_coins(
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> MyCoins:
    return await service.my_coins(session, principal)


@rewards_router.post(
    "/me/rewards/{reward_id}/redeem",
    response_model=RedemptionOut,
    status_code=status.HTTP_201_CREATED,
)
async def redeem(
    reward_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> RedemptionOut:
    return await service.redeem(session, principal, reward_id)


@rewards_router.post("/me/redemptions/{redemption_id}/cancel", response_model=RedemptionOut)
async def cancel_redemption(
    redemption_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> RedemptionOut:
    return await service.cancel_my_redemption(session, principal, redemption_id)

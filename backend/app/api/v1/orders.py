from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user, get_redis, require_approver, require_guard, require_roles
from app.api.v1.idem import run_idempotent
from app.core.database import get_session
from app.core.security import Principal
from app.domain.constants import CONFIG_ROLES
from app.present import service_order_dict
from app.schemas.dto import ServiceOrderIn
from app.services.orders import approve_order, bill_order, create_order, list_orders

router = APIRouter()


@router.get("")
async def orders(
    status: str | None = None,
    limit: int = 200,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(get_current_user),
):
    rows = await list_orders(session, user, status, min(max(limit, 1), 200))
    return [service_order_dict(row) for row in rows]


@router.post("", status_code=201)
async def create(
    payload: ServiceOrderIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(require_guard),
    redis=Depends(get_redis),
):
    async def produce() -> dict:
        order = await create_order(session, user, payload)
        return service_order_dict(order)

    return await run_idempotent(session, redis, request, user, payload.model_dump_json(), 201, produce)


@router.post("/{order_id}/approve")
async def approve(
    order_id: uuid.UUID,
    request: Request,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(require_approver),
    redis=Depends(get_redis),
):
    async def produce() -> dict:
        order = await approve_order(session, user, order_id)
        return service_order_dict(order)

    return await run_idempotent(session, redis, request, user, str(order_id), 200, produce)


@router.post("/{order_id}/bill")
async def bill(
    order_id: uuid.UUID,
    request: Request,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(require_roles(*CONFIG_ROLES)),
    redis=Depends(get_redis),
):
    async def produce() -> dict:
        order = await bill_order(session, user, order_id)
        return service_order_dict(order)

    return await run_idempotent(session, redis, request, user, str(order_id), 200, produce)

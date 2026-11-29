from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user, get_redis, require_receipt
from app.api.v1.idem import run_idempotent
from app.core.database import get_session
from app.core.errors import AppError
from app.core.security import Principal
from app.models import Operation
from app.present import operation_dict
from app.schemas.dto import OpenOperation
from app.services.access import scope_client, visible_client
from app.services.yard import open_operation

router = APIRouter()


@router.get("")
async def list_operations(
    status: str | None = None,
    limit: int = 200,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(get_current_user),
):
    stmt = scope_client(select(Operation), user, Operation.client_id)
    if status:
        stmt = stmt.where(Operation.status == status)
    stmt = stmt.order_by(Operation.created_at.desc()).limit(min(max(limit, 1), 200))
    rows = (await session.execute(stmt)).scalars().all()
    return [operation_dict(row) for row in rows]


@router.get("/{operation_id}")
async def get_operation(
    operation_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(get_current_user),
):
    operation = await session.get(Operation, operation_id)
    if operation is None:
        raise AppError(404, "NOT_FOUND", "La operación no existe")
    visible_client(user, operation.client_id)
    return operation_dict(operation)


@router.post("", status_code=201)
async def open_receipt(
    payload: OpenOperation,
    request: Request,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(require_receipt),
    redis=Depends(get_redis),
):
    async def produce() -> dict:
        operation, _created = await open_operation(session, user, payload)
        return operation_dict(operation)

    return await run_idempotent(session, redis, request, user, payload.model_dump_json(), 201, produce)

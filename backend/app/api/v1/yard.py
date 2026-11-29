from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user, get_redis, get_storage, require_guard
from app.api.v1.idem import run_idempotent
from app.core.database import get_session
from app.core.errors import AppError
from app.core.security import Principal
from app.models import YardEntry
from app.present import yard_entry_dict
from app.schemas.dto import CheckIn, CheckoutIn, DockIn
from app.services.access import visible_client
from app.services.yard import assign_dock, check_in, check_out, list_entries, occupancy

router = APIRouter()


async def _urls(storage, evidence: list) -> dict[str, str]:
    found: dict[str, str] = {}
    for item in evidence or []:
        key = item.get("object_key")
        if not key:
            continue
        try:
            found[key] = await storage.presign(key)
        except AppError:
            continue
    return found


@router.get("/occupancy")
async def yard_occupancy(
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(get_current_user),
):
    return await occupancy(session, user)


@router.get("/entries")
async def yard_entries(
    status: str | None = None,
    limit: int = 200,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(get_current_user),
):
    rows = await list_entries(session, user, status, min(max(limit, 1), 200))
    return [yard_entry_dict(row) for row in rows]


@router.get("/entries/{entry_id}")
async def yard_entry(
    entry_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(get_current_user),
    storage=Depends(get_storage),
):
    entry = await session.get(YardEntry, entry_id)
    if entry is None:
        raise AppError(404, "NOT_FOUND", "La visita no existe")
    visible_client(user, entry.client_id)
    return yard_entry_dict(entry, await _urls(storage, entry.guard_evidence_json))


@router.post("/entries", status_code=201)
async def create_entry(
    payload: CheckIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(require_guard),
    redis=Depends(get_redis),
    storage=Depends(get_storage),
):
    async def produce() -> dict:
        result = await check_in(session, user, storage, payload)
        body = {
            "entry": yard_entry_dict(result["entry"]),
            "service_order_id": result["service_order_id"],
            "warning": result["warning"],
            "blocked": result["blocked"],
            "alert_role": result["alert_role"],
            "external_channels": result["external_channels"],
        }
        return body

    return await run_idempotent(session, redis, request, user, payload.model_dump_json(), 201, produce)


@router.post("/entries/{entry_id}/dock")
async def dock(
    entry_id: uuid.UUID,
    payload: DockIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(require_guard),
    redis=Depends(get_redis),
):
    async def produce() -> dict:
        entry = await assign_dock(session, user, entry_id, payload)
        return yard_entry_dict(entry)

    canonical = f"{entry_id}|{payload.model_dump_json()}"
    return await run_idempotent(session, redis, request, user, canonical, 200, produce)


@router.post("/entries/{entry_id}/checkout")
async def checkout(
    entry_id: uuid.UUID,
    payload: CheckoutIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(require_guard),
    redis=Depends(get_redis),
):
    async def produce() -> dict:
        entry = await check_out(session, user, entry_id, payload)
        return yard_entry_dict(entry)

    canonical = f"{entry_id}|{payload.model_dump_json()}"
    return await run_idempotent(session, redis, request, user, canonical, 200, produce)

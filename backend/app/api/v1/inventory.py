from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user, get_redis, get_storage, require_approver, require_receipt, require_warehouse
from app.api.v1.idem import run_idempotent
from app.api.v1.paging import decode_cursor, encode_cursor
from app.core.database import get_session
from app.core.security import Principal
from app.present import ledger_dict, location_dict, unit_dict
from app.schemas.dto import LpnIn, MoveIn, ReceiptIn, ReleaseIn
from app.services.inventory import (
    ledger_page,
    list_units,
    putaway,
    receive,
    release_by_lpn,
    relocate,
    ship_unit,
    suggest_location,
    _unit_by_lpn,
)

router = APIRouter()


@router.get("/units")
async def units(
    status: str | None = None,
    limit: int = 200,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(get_current_user),
):
    rows = await list_units(session, user, status, min(max(limit, 1), 200))
    return [unit_dict(row) for row in rows]


@router.get("/lpn/{barcode}")
async def by_lpn(
    barcode: str,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(get_current_user),
):
    unit = await _unit_by_lpn(session, user, barcode.strip().upper(), lock=False)
    return unit_dict(unit)


@router.get("/lpn/{barcode}/slotting")
async def slotting(
    barcode: str,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(get_current_user),
):
    location = await suggest_location(session, user, barcode.strip().upper())
    if location is None:
        return {"location": None}
    return {"location": location_dict(location)}


@router.post("/receipts", status_code=201)
async def receipt(
    payload: ReceiptIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(require_receipt),
    redis=Depends(get_redis),
    storage=Depends(get_storage),
):
    async def produce() -> dict:
        unit = await receive(session, user, storage, payload)
        return unit_dict(unit)

    return await run_idempotent(session, redis, request, user, payload.model_dump_json(), 201, produce)


@router.post("/putaway")
async def put_away(
    payload: MoveIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(require_warehouse),
    redis=Depends(get_redis),
):
    async def produce() -> dict:
        unit = await putaway(session, user, payload)
        return unit_dict(unit)

    return await run_idempotent(session, redis, request, user, payload.model_dump_json(), 200, produce)


@router.post("/relocate")
async def move(
    payload: MoveIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(require_warehouse),
    redis=Depends(get_redis),
):
    async def produce() -> dict:
        unit = await relocate(session, user, payload)
        return unit_dict(unit)

    return await run_idempotent(session, redis, request, user, payload.model_dump_json(), 200, produce)


@router.post("/ship")
async def ship(
    payload: LpnIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(require_warehouse),
    redis=Depends(get_redis),
):
    async def produce() -> dict:
        unit = await ship_unit(session, user, payload.lpn_barcode, payload.notes)
        return unit_dict(unit)

    return await run_idempotent(session, redis, request, user, payload.model_dump_json(), 200, produce)


@router.post("/release")
async def release(
    payload: ReleaseIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(require_approver),
    redis=Depends(get_redis),
):
    async def produce() -> dict:
        unit = await release_by_lpn(session, user, payload.lpn_barcode, payload.notes)
        return unit_dict(unit)

    return await run_idempotent(session, redis, request, user, payload.model_dump_json(), 200, produce)


@router.get("/ledger")
async def ledger(
    unit_id: uuid.UUID | None = None,
    cursor: str | None = None,
    limit: int = 50,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(get_current_user),
):
    page_size = min(max(limit, 1), 200)
    decoded = decode_cursor(cursor) if cursor else None
    rows = await ledger_page(session, user, unit_id=unit_id, cursor=decoded, limit=page_size)
    next_cursor = None
    if len(rows) > page_size:
        last = rows[page_size - 1]
        next_cursor = encode_cursor(last.created_at, last.id)
        rows = rows[:page_size]
    return {"items": [ledger_dict(row) for row in rows], "next_cursor": next_cursor}

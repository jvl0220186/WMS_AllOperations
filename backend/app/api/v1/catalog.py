from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user, require_config
from app.core.database import get_session
from app.core.security import Principal
from app.present import client_dict, location_dict, rule_dict, sku_dict, yard_rule_dict, zone_dict
from app.schemas.dto import ClientIn, LocationIn, RuleIn, SkuIn, YardRuleIn, ZoneIn
from app.services import catalog as catalog_service

router = APIRouter()


@router.get("/clients")
async def clients(session: AsyncSession = Depends(get_session), user: Principal = Depends(get_current_user)):
    rows = await catalog_service.list_clients(session, user)
    return [client_dict(row) for row in rows]


@router.post("/clients", status_code=201)
async def create_client(
    payload: ClientIn,
    session: AsyncSession = Depends(get_session),
    _user: Principal = Depends(require_config),
):
    client, rule = await catalog_service.create_client(session, payload)
    return {"client": client_dict(client), "yard_rule": yard_rule_dict(rule)}


@router.get("/clients/{client_id}/yard-rules")
async def get_rule(
    client_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(get_current_user),
):
    rule = await catalog_service.get_rule(session, user, client_id)
    return yard_rule_dict(rule)


@router.put("/clients/{client_id}/yard-rules")
async def put_rule(
    client_id: uuid.UUID,
    payload: YardRuleIn,
    session: AsyncSession = Depends(get_session),
    _user: Principal = Depends(require_config),
):
    rule = await catalog_service.update_rule(session, client_id, payload)
    return yard_rule_dict(rule)


@router.get("/zones")
async def zones(session: AsyncSession = Depends(get_session), _user: Principal = Depends(get_current_user)):
    return [zone_dict(row) for row in await catalog_service.list_zones(session)]


@router.post("/zones", status_code=201)
async def create_zone(
    payload: ZoneIn,
    session: AsyncSession = Depends(get_session),
    _user: Principal = Depends(require_config),
):
    return zone_dict(await catalog_service.create_zone(session, payload))


@router.get("/locations")
async def locations(session: AsyncSession = Depends(get_session), _user: Principal = Depends(get_current_user)):
    return [location_dict(location, code) for location, code in await catalog_service.list_locations(session)]


@router.post("/locations", status_code=201)
async def create_location(
    payload: LocationIn,
    session: AsyncSession = Depends(get_session),
    _user: Principal = Depends(require_config),
):
    location = await catalog_service.create_location(session, payload)
    return location_dict(location)


@router.get("/skus")
async def skus(
    client_id: uuid.UUID | None = None,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(get_current_user),
):
    rows = await catalog_service.list_skus(session, user, client_id)
    return [sku_dict(row) for row in rows]


@router.post("/skus", status_code=201)
async def create_sku(
    payload: SkuIn,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(require_config),
):
    return sku_dict(await catalog_service.create_sku(session, user, payload))


@router.get("/notification-rules")
async def rules(session: AsyncSession = Depends(get_session), _user: Principal = Depends(get_current_user)):
    return [rule_dict(row) for row in await catalog_service.list_rules(session)]


@router.put("/notification-rules")
async def put_rule(
    payload: RuleIn,
    session: AsyncSession = Depends(get_session),
    _user: Principal = Depends(require_config),
):
    return rule_dict(await catalog_service.upsert_rule(session, payload))

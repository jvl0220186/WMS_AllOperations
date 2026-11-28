from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import Principal
from app.models import Client, Location, NotificationRule, SkuMaster, WarehouseZone, YardRule
from app.schemas.dto import ClientIn, LocationIn, RuleIn, SkuIn, YardRuleIn, ZoneIn
from app.services.access import scope_client, visible_client
from app.services.clock import utcnow


async def create_client(session: AsyncSession, payload: ClientIn) -> tuple[Client, YardRule]:
    client = Client(code=payload.code, name=payload.name.strip(), tax_id=payload.tax_id)
    session.add(client)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise AppError(409, "CLIENT_CODE_TAKEN", "Ese código de cliente ya existe") from exc
    rule = YardRule(client_id=client.id)
    session.add(rule)
    await session.flush()
    return client, rule


async def list_clients(session: AsyncSession, principal: Principal):
    stmt = scope_client(select(Client), principal, Client.id).order_by(Client.code)
    return (await session.execute(stmt)).scalars().all()


async def update_rule(session: AsyncSession, client_id: uuid.UUID, payload: YardRuleIn) -> YardRule:
    rule = await session.scalar(select(YardRule).where(YardRule.client_id == client_id).with_for_update())
    if rule is None:
        raise AppError(404, "NOT_FOUND", "El cliente no tiene regla de patio")
    rule.max_trailers_allowed = payload.max_trailers_allowed
    rule.warning_threshold_pct = payload.warning_threshold_pct
    rule.free_stay_hours = payload.free_stay_hours
    rule.daily_demurrage_rate = payload.daily_demurrage_rate
    rule.auto_block_on_limit = payload.auto_block_on_limit
    rule.auto_generate_os = payload.auto_generate_os
    rule.updated_at = utcnow()
    await session.flush()
    return rule


async def get_rule(session: AsyncSession, principal: Principal, client_id: uuid.UUID) -> YardRule:
    visible_client(principal, client_id)
    rule = await session.scalar(select(YardRule).where(YardRule.client_id == client_id))
    if rule is None:
        raise AppError(404, "NOT_FOUND", "El cliente no tiene regla de patio")
    return rule


async def create_zone(session: AsyncSession, payload: ZoneIn) -> WarehouseZone:
    zone = WarehouseZone(
        code=payload.code,
        name=payload.name.strip(),
        zone_type=payload.zone_type,
        dedicated_client_id=payload.dedicated_client_id,
    )
    session.add(zone)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise AppError(409, "ZONE_CODE_TAKEN", "Ese código de zona ya existe") from exc
    return zone


async def list_zones(session: AsyncSession):
    return (await session.execute(select(WarehouseZone).order_by(WarehouseZone.code))).scalars().all()


async def create_location(session: AsyncSession, payload: LocationIn) -> Location:
    zone = await session.get(WarehouseZone, payload.zone_id)
    if zone is None or not zone.is_active:
        raise AppError(422, "ZONE_NOT_FOUND", "La zona no existe")
    location = Location(
        zone_id=zone.id,
        barcode=payload.barcode,
        aisle=payload.aisle,
        rack=payload.rack,
        level=payload.level,
        pick_sequence=payload.pick_sequence,
        max_pallets=payload.max_pallets,
        current_pallets=0,
        is_blocked=False,
    )
    session.add(location)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise AppError(409, "LOCATION_BARCODE_TAKEN", "Ese código de ubicación ya existe") from exc
    return location


async def list_locations(session: AsyncSession):
    rows = (
        await session.execute(
            select(Location, WarehouseZone.code)
            .join(WarehouseZone, WarehouseZone.id == Location.zone_id)
            .order_by(Location.pick_sequence, Location.barcode)
        )
    ).all()
    return rows


async def create_sku(session: AsyncSession, principal: Principal, payload: SkuIn) -> SkuMaster:
    visible_client(principal, payload.client_id)
    sku = SkuMaster(
        client_id=payload.client_id,
        part_number=payload.part_number,
        description_en=payload.description_en.strip(),
        description_es=payload.description_es,
        default_uom=payload.default_uom,
        country_of_origin=payload.country_of_origin,
        is_hazmat=payload.is_hazmat,
        hazmat_un_code=payload.hazmat_un_code,
        hts_code_usa=payload.hts_code_usa,
        tigie_code_mx=payload.tigie_code_mx,
        compliance_verified=False,
        reference_images=[],
    )
    session.add(sku)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise AppError(409, "SKU_EXISTS", "Ese número de parte ya existe para el cliente") from exc
    return sku


async def list_skus(session: AsyncSession, principal: Principal, client_id: uuid.UUID | None):
    stmt = scope_client(select(SkuMaster), principal, SkuMaster.client_id)
    if client_id and principal.role != "CLIENT":
        stmt = stmt.where(SkuMaster.client_id == client_id)
    stmt = stmt.order_by(SkuMaster.part_number).limit(300)
    return (await session.execute(stmt)).scalars().all()


async def upsert_rule(session: AsyncSession, payload: RuleIn) -> NotificationRule:
    if not payload.is_active and payload.severity in {"HIGH", "STOPPER"}:
        others = await session.scalar(
            select(func.count())
            .select_from(NotificationRule)
            .where(
                NotificationRule.event_code == payload.event_code,
                NotificationRule.is_active.is_(True),
                NotificationRule.target_role != payload.target_role,
            )
        )
        if int(others or 0) == 0:
            raise AppError(
                422,
                "ESCALATION_REQUIRES_RECIPIENT",
                "La alerta crítica necesita al menos un destinatario activo y un SLA",
            )
    existing = await session.scalar(
        select(NotificationRule).where(
            NotificationRule.event_code == payload.event_code,
            NotificationRule.target_role == payload.target_role,
        )
    )
    if existing is None:
        existing = NotificationRule(
            event_code=payload.event_code,
            severity=payload.severity,
            target_role=payload.target_role,
            sla_minutes=payload.sla_minutes,
            is_active=payload.is_active,
        )
        session.add(existing)
    else:
        existing.severity = payload.severity
        existing.sla_minutes = payload.sla_minutes
        existing.is_active = payload.is_active
    await session.flush()
    return existing


async def list_rules(session: AsyncSession):
    return (
        await session.execute(select(NotificationRule).order_by(NotificationRule.event_code, NotificationRule.target_role))
    ).scalars().all()

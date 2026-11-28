from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.logging import folio_var
from app.core.security import Principal
from app.domain.constants import HOLDING_STATUSES
from app.models import InventoryLedger, InventoryUnit, Location, Operation, SkuMaster, WarehouseZone
from app.schemas.dto import MoveIn, ReceiptIn
from app.services.access import scope_client, visible_client
from app.services.clock import as_business_time
from app.services.evidence import stored_evidence
from app.services.incidents import open_incident
from app.services.numbering import make_lpn

HOLDING = set(HOLDING_STATUSES)


def required_zone_type(unit: InventoryUnit) -> str | None:
    if unit.status == "DAMAGED":
        return "DAMAGED"
    if unit.status in {"QUARANTINE_DOC", "QUARANTINE_PHYS", "BLOQUEADO_GLOSA"}:
        return "QUARANTINE"
    if unit.is_hazmat:
        return "HAZMAT"
    if unit.is_inbond:
        return "INBOND"
    return None


def zone_accepts(zone: WarehouseZone, unit: InventoryUnit) -> bool:
    required = required_zone_type(unit)
    if required is not None:
        return zone.zone_type == required
    if zone.zone_type == "GENERAL":
        return True
    if zone.zone_type == "CLIENT_DEDICATED":
        return zone.dedicated_client_id == unit.client_id
    return False


def _add_ledger(
    session: AsyncSession,
    unit: InventoryUnit,
    event_type: str,
    principal: Principal,
    quantity_delta: Decimal,
    from_location_id: uuid.UUID | None = None,
    to_location_id: uuid.UUID | None = None,
    notes: str | None = None,
) -> None:
    session.add(
        InventoryLedger(
            inventory_unit_id=unit.id,
            event_type=event_type,
            from_location_id=from_location_id,
            to_location_id=to_location_id,
            quantity_delta=quantity_delta,
            performed_by=principal.id,
            notes=notes,
        )
    )


async def _operation(session: AsyncSession, principal: Principal, operation_id: uuid.UUID) -> Operation:
    operation = await session.get(Operation, operation_id)
    if operation is None:
        raise AppError(404, "NOT_FOUND", "La operación no existe")
    visible_client(principal, operation.client_id)
    if operation.status == "COMPLETED":
        raise AppError(409, "OPERATION_CLOSED", "La operación ya está cerrada")
    folio_var.set(operation.folio)
    return operation


async def _unit_by_lpn(session: AsyncSession, principal: Principal, lpn: str, *, lock: bool) -> InventoryUnit:
    stmt = select(InventoryUnit).where(InventoryUnit.lpn_barcode == lpn)
    if lock:
        stmt = stmt.with_for_update()
    unit = await session.scalar(stmt)
    if unit is None:
        raise AppError(404, "LPN_NOT_FOUND", "El LPN no existe")
    visible_client(principal, unit.client_id)
    return unit


async def _location_by_barcode(session: AsyncSession, barcode: str, *, lock: bool) -> tuple[Location, WarehouseZone]:
    stmt = (
        select(Location, WarehouseZone)
        .join(WarehouseZone, WarehouseZone.id == Location.zone_id)
        .where(Location.barcode == barcode)
    )
    if lock:
        stmt = stmt.with_for_update(of=Location)
    row = (await session.execute(stmt)).one_or_none()
    if row is None:
        raise AppError(404, "LOCATION_NOT_FOUND", "La ubicación no existe")
    return row


def _ensure_capacity(location: Location) -> None:
    if location.is_blocked:
        raise AppError(422, "LOCATION_BLOCKED", "La ubicación está bloqueada")
    if location.current_pallets >= location.max_pallets:
        raise AppError(409, "LOCATION_FULL", "La ubicación no tiene espacio")


async def receive(session: AsyncSession, principal: Principal, storage, payload: ReceiptIn) -> InventoryUnit:
    operation = await _operation(session, principal, payload.operation_id)
    evidence = await stored_evidence(storage, payload.evidence)
    event_time = as_business_time(payload.device_captured_at)
    sku = None
    if payload.part_number:
        sku = await session.scalar(
            select(SkuMaster).where(
                SkuMaster.client_id == operation.client_id,
                SkuMaster.part_number == payload.part_number,
            )
        )
    is_hazmat = payload.is_hazmat or bool(sku and sku.is_hazmat)
    notes = payload.notes or ""
    if payload.part_number and sku is None:
        notes = f"Parte sin catálogo: {payload.part_number}. {notes}".strip()

    if payload.has_damage:
        status = "DAMAGED"
    elif payload.missing_packing_list or payload.missing_invoice:
        status = "QUARANTINE_DOC"
    else:
        status = "RECEIVED"

    unit = InventoryUnit(
        lpn_barcode=payload.lpn_barcode or make_lpn(),
        operation_id=operation.id,
        client_id=operation.client_id,
        sku_id=sku.id if sku else None,
        quantity=payload.quantity,
        uom=payload.uom,
        status=status,
        is_hazmat=is_hazmat,
        is_inbond=payload.is_inbond,
        has_damage=payload.has_damage,
        origin_label_present=payload.origin_label_present,
        evidence_photos=evidence,
        device_captured_at=payload.device_captured_at,
    )
    session.add(unit)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise AppError(409, "LPN_DUPLICATE", "Ese LPN ya existe") from exc

    _add_ledger(session, unit, "RECEIPT", principal, payload.quantity, notes=notes or None)
    if status in HOLDING:
        _add_ledger(session, unit, "QUARANTINE_LOCK", principal, Decimal("0"), notes=status)
        if payload.missing_packing_list and operation.status == "RECEIVING":
            operation.status = "PENDING_DOCS"
        if payload.missing_invoice and operation.status == "RECEIVING":
            operation.status = "PENDING_DOCS"
        if payload.missing_packing_list:
            await open_incident(
                session,
                operation_id=operation.id,
                inventory_unit_id=unit.id,
                incident_type="MISSING_PKL",
                severity="HIGH",
                device_captured_at=event_time,
            )
        if payload.missing_invoice:
            await open_incident(
                session,
                operation_id=operation.id,
                inventory_unit_id=unit.id,
                incident_type="MISSING_INVOICE",
                severity="HIGH",
                device_captured_at=event_time,
            )
        if not payload.origin_label_present:
            await open_incident(
                session,
                operation_id=operation.id,
                inventory_unit_id=unit.id,
                incident_type="NO_ORIGIN_LABELS",
                severity="MEDIUM",
                device_captured_at=event_time,
            )
        if payload.has_damage:
            await open_incident(
                session,
                operation_id=operation.id,
                inventory_unit_id=unit.id,
                incident_type="PHYSICAL_DAMAGE",
                severity="HIGH",
                device_captured_at=event_time,
            )
    elif not payload.origin_label_present:
        await open_incident(
            session,
            operation_id=operation.id,
            inventory_unit_id=unit.id,
            incident_type="NO_ORIGIN_LABELS",
            severity="MEDIUM",
            device_captured_at=event_time,
        )
    await session.flush()
    return unit


async def suggest_location(session: AsyncSession, principal: Principal, lpn: str) -> Location | None:
    unit = await _unit_by_lpn(session, principal, lpn, lock=False)
    rows = (
        await session.execute(
            select(Location, WarehouseZone)
            .join(WarehouseZone, WarehouseZone.id == Location.zone_id)
            .where(
                Location.is_blocked.is_(False),
                Location.current_pallets < Location.max_pallets,
                WarehouseZone.is_active.is_(True),
            )
            .order_by(Location.pick_sequence, Location.barcode)
        )
    ).all()
    for location, zone in rows:
        if zone_accepts(zone, unit):
            return location
    return None


async def putaway(session: AsyncSession, principal: Principal, payload: MoveIn) -> InventoryUnit:
    unit = await _unit_by_lpn(session, principal, payload.lpn_barcode, lock=True)
    if unit.status == "SHIPPED":
        raise AppError(409, "ALREADY_SHIPPED", "El LPN ya salió")
    if unit.location_id is not None:
        raise AppError(409, "ALREADY_LOCATED", "El LPN ya tiene ubicación. Use reubicación")
    location, zone = await _location_by_barcode(session, payload.location_barcode, lock=True)
    if not zone.is_active or not zone_accepts(zone, unit):
        raise AppError(422, "ZONE_NOT_ALLOWED", "La zona no corresponde a la mercancía")
    _ensure_capacity(location)
    location.current_pallets += 1
    unit.location_id = location.id
    if unit.status == "RECEIVED":
        unit.status = "PUTAWAY_DONE"
    _add_ledger(
        session,
        unit,
        "PUTAWAY",
        principal,
        Decimal("0"),
        to_location_id=location.id,
        notes=payload.notes,
    )
    await session.flush()
    return unit


async def relocate(session: AsyncSession, principal: Principal, payload: MoveIn) -> InventoryUnit:
    unit = await _unit_by_lpn(session, principal, payload.lpn_barcode, lock=True)
    if unit.status == "SHIPPED":
        raise AppError(409, "ALREADY_SHIPPED", "El LPN ya salió")
    if unit.location_id is None:
        raise AppError(409, "NOT_LOCATED", "El LPN todavía no está ubicado")
    destination_id = await session.scalar(select(Location.id).where(Location.barcode == payload.location_barcode))
    if destination_id is None:
        raise AppError(404, "LOCATION_NOT_FOUND", "La ubicación no existe")
    if destination_id == unit.location_id:
        raise AppError(409, "SAME_LOCATION", "El LPN ya está en esa ubicación")
    locked: dict[uuid.UUID, Location] = {}
    for ident in sorted((unit.location_id, destination_id), key=str):
        row = await session.get(Location, ident, with_for_update=True)
        if row is None:
            raise AppError(409, "LOCATION_COUNT", "La ubicación no existe")
        locked[ident] = row
    origin = locked[unit.location_id]
    destination = locked[destination_id]
    zone = await session.get(WarehouseZone, destination.zone_id)
    if zone is None or not zone_accepts(zone, unit):
        if unit.status in HOLDING:
            raise AppError(
                409,
                "MOVE_BLOCKED",
                "No se puede mover mercancía en cuarentena, dañada o bloqueada por glosa fuera de su zona",
            )
        raise AppError(422, "ZONE_NOT_ALLOWED", "La zona no corresponde a la mercancía")
    _ensure_capacity(destination)
    if origin.current_pallets <= 0:
        raise AppError(409, "LOCATION_COUNT", "El contador de la ubicación de origen no cuadra")
    origin.current_pallets -= 1
    destination.current_pallets += 1
    previous = unit.location_id
    unit.location_id = destination.id
    _add_ledger(
        session,
        unit,
        "RELOCATE",
        principal,
        Decimal("0"),
        from_location_id=previous,
        to_location_id=destination.id,
        notes=payload.notes,
    )
    await session.flush()
    return unit


async def ship_unit(session: AsyncSession, principal: Principal, lpn: str, notes: str | None) -> InventoryUnit:
    unit = await _unit_by_lpn(session, principal, lpn, lock=True)
    if unit.status in HOLDING:
        raise AppError(409, "SHIP_BLOCKED", "No se puede embarcar mercancía retenida, dañada o bloqueada por glosa")
    if unit.status not in {"PUTAWAY_DONE", "READY_TO_SHIP", "ALLOCATED"}:
        raise AppError(409, "NOT_READY_TO_SHIP", "El LPN no está ubicado para embarque")
    previous = unit.location_id
    if previous is not None:
        location = await session.get(Location, previous, with_for_update=True)
        if location is None or location.current_pallets <= 0:
            raise AppError(409, "LOCATION_COUNT", "El contador de la ubicación no cuadra")
        location.current_pallets -= 1
    unit.location_id = None
    unit.status = "SHIPPED"
    _add_ledger(session, unit, "SHIP", principal, -unit.quantity, from_location_id=previous, notes=notes)
    await session.flush()
    return unit


async def release_unit(session: AsyncSession, principal: Principal, unit: InventoryUnit, notes: str) -> InventoryUnit:
    visible_client(principal, unit.client_id)
    if unit.status not in HOLDING:
        raise AppError(409, "NOT_HELD", "El LPN no está retenido")
    unit.status = "PUTAWAY_DONE" if unit.location_id else "RECEIVED"
    _add_ledger(session, unit, "RELEASE", principal, Decimal("0"), notes=notes)
    await session.flush()
    return unit


async def release_by_lpn(session: AsyncSession, principal: Principal, lpn: str, notes: str) -> InventoryUnit:
    unit = await _unit_by_lpn(session, principal, lpn, lock=True)
    return await release_unit(session, principal, unit, notes)


async def list_units(session: AsyncSession, principal: Principal, status: str | None, limit: int):
    stmt = scope_client(select(InventoryUnit), principal, InventoryUnit.client_id)
    if status:
        stmt = stmt.where(InventoryUnit.status == status)
    stmt = stmt.order_by(InventoryUnit.created_at.desc()).limit(limit)
    return (await session.execute(stmt)).scalars().all()


async def ledger_page(
    session: AsyncSession,
    principal: Principal,
    *,
    unit_id: uuid.UUID | None,
    cursor: tuple | None,
    limit: int,
):
    stmt = select(InventoryLedger).join(InventoryUnit, InventoryUnit.id == InventoryLedger.inventory_unit_id)
    stmt = scope_client(stmt, principal, InventoryUnit.client_id)
    if unit_id:
        stmt = stmt.where(InventoryLedger.inventory_unit_id == unit_id)
    if cursor is not None:
        moment, ident = cursor
        stmt = stmt.where(
            or_(
                InventoryLedger.created_at < moment,
                and_(InventoryLedger.created_at == moment, InventoryLedger.id < ident),
            )
        )
    stmt = stmt.order_by(InventoryLedger.created_at.desc(), InventoryLedger.id.desc()).limit(limit + 1)
    rows = (await session.execute(stmt)).scalars().all()
    return rows

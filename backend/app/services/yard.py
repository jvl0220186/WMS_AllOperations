from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.logging import folio_var
from app.core.security import Principal
from app.domain.constants import FLOW_BY_ARRIVAL, YARD_ACTIVE_TRAILER, YARD_OCCUPYING
from app.models import Client, InventoryUnit, NotificationRule, Operation, ServiceOrder, YardEntry, YardRule
from app.schemas.dto import CheckIn, CheckoutIn, DockIn, OpenOperation
from app.services.access import scope_client, visible_client
from app.services.clock import as_business_time, utcnow
from app.services.evidence import stored_evidence
from app.services.incidents import open_incident
from app.services.numbering import make_code


async def _rule_for_update(session: AsyncSession, client_id: uuid.UUID) -> YardRule:
    rule = await session.scalar(select(YardRule).where(YardRule.client_id == client_id).with_for_update())
    if rule is None:
        raise AppError(422, "YARD_RULE_MISSING", "El cliente no tiene regla de patio")
    return rule


async def check_in(session: AsyncSession, principal: Principal, storage, payload: CheckIn) -> dict:
    client = await session.get(Client, payload.client_id)
    if client is None or not client.is_active:
        raise AppError(404, "CLIENT_NOT_FOUND", "El cliente no existe o está inactivo")
    visible_client(principal, client.id)
    evidence = await stored_evidence(storage, payload.evidence)
    rule = await _rule_for_update(session, client.id)
    duplicate = await session.scalar(
        select(YardEntry.id).where(
            YardEntry.trailer_number == payload.trailer_number,
            YardEntry.status.in_(YARD_ACTIVE_TRAILER),
        )
    )
    if duplicate is not None:
        raise AppError(409, "TRAILER_ALREADY_IN_YARD", "La caja ya está registrada en patio")

    occupying = await session.scalar(
        select(func.count())
        .select_from(YardEntry)
        .where(YardEntry.client_id == client.id, YardEntry.status.in_(YARD_OCCUPYING))
    )
    occupying = int(occupying or 0)
    over_limit = occupying >= rule.max_trailers_allowed
    event_time = as_business_time(payload.device_captured_at)
    status = "IN_YARD"
    if over_limit and rule.auto_block_on_limit:
        status = "BLOCKED_OVERLIMIT"
    entry = YardEntry(
        client_id=client.id,
        operation_type=payload.operation_type,
        transport_mode=payload.transport_mode,
        tractor_plate=payload.tractor_plate,
        trailer_number=payload.trailer_number,
        seal_number_in=payload.seal_number_in,
        status=status,
        check_in_at=event_time if status == "IN_YARD" else utcnow(),
        free_stay_expires_at=event_time + timedelta(hours=rule.free_stay_hours),
        guard_evidence_json=evidence,
        created_by=principal.id,
        device_captured_at=payload.device_captured_at,
    )
    # El reloj de estadía de un ingreso bloqueado arranca cuando supervisión lo libera.
    if status == "BLOCKED_OVERLIMIT":
        entry.free_stay_expires_at = utcnow() + timedelta(hours=rule.free_stay_hours)
    session.add(entry)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise AppError(409, "TRAILER_ALREADY_IN_YARD", "La caja ya está registrada en patio") from exc

    service_order_id = None
    if over_limit and rule.auto_generate_os:
        order = ServiceOrder(
            os_number=make_code("OS"),
            client_id=client.id,
            yard_entry_id=entry.id,
            charge_type="OVERLIMIT_ACCESS",
            amount=rule.daily_demurrage_rate,
            currency="USD",
            status="PENDING_APPROVAL",
            generated_by_ai=False,
            notes="Acceso por encima del cupo de patio",
        )
        session.add(order)
        await session.flush()
        service_order_id = str(order.id)

    warning = None
    if not over_limit and rule.max_trailers_allowed:
        pct = ((occupying + 1) / rule.max_trailers_allowed) * 100
        if pct >= rule.warning_threshold_pct:
            warning = "El cliente está cerca del cupo de patio"
    alert_role = None
    if status == "BLOCKED_OVERLIMIT":
        rule_row = await session.scalar(
            select(NotificationRule.target_role).where(
                NotificationRule.event_code == "YARD_OVERLIMIT",
                NotificationRule.is_active.is_(True),
            )
        )
        alert_role = rule_row or "SUPERVISOR"
    return {
        "entry": entry,
        "service_order_id": service_order_id,
        "warning": warning,
        "blocked": status == "BLOCKED_OVERLIMIT",
        "alert_role": alert_role,
        "external_channels": "not_configured" if status == "BLOCKED_OVERLIMIT" else None,
    }


async def assign_dock(session: AsyncSession, principal: Principal, entry_id: uuid.UUID, payload: DockIn) -> YardEntry:
    entry = await session.get(YardEntry, entry_id, with_for_update=True)
    if entry is None:
        raise AppError(404, "NOT_FOUND", "La visita no existe")
    visible_client(principal, entry.client_id)
    if entry.status not in {"IN_YARD", "AT_DOCK"}:
        raise AppError(409, "DOCK_NOT_ALLOWED", "Solo se asigna andén a una unidad dentro de patio")
    entry.dock_door = payload.dock_door
    entry.status = "AT_DOCK"
    await session.flush()
    return entry


async def check_out(session: AsyncSession, principal: Principal, entry_id: uuid.UUID, payload: CheckoutIn) -> YardEntry:
    entry = await session.get(YardEntry, entry_id, with_for_update=True)
    if entry is None:
        raise AppError(404, "NOT_FOUND", "La visita no existe")
    visible_client(principal, entry.client_id)
    if entry.status == "EXITED":
        raise AppError(409, "ALREADY_EXITED", "La unidad ya salió")
    if entry.status == "BLOCKED_OVERLIMIT":
        raise AppError(409, "STILL_BLOCKED", "La unidad sigue bloqueada por cupo")
    open_units = (
        await session.execute(
            select(InventoryUnit.status)
            .join(Operation, Operation.id == InventoryUnit.operation_id)
            .where(Operation.yard_entry_id == entry.id, InventoryUnit.status != "SHIPPED")
        )
    ).first()
    if open_units is not None:
        raise AppError(409, "LOAD_NOT_CLOSED", "La salida está bloqueada: hay mercancía sin embarcar")
    entry.seal_number_out = payload.seal_number_out
    entry.status = "EXITED"
    entry.check_out_at = utcnow()
    await session.flush()
    return entry


async def open_operation(session: AsyncSession, principal: Principal, payload: OpenOperation) -> tuple[Operation, bool]:
    entry = await session.get(YardEntry, payload.yard_entry_id, with_for_update=True)
    if entry is None:
        raise AppError(404, "NOT_FOUND", "La visita no existe")
    visible_client(principal, entry.client_id)
    if entry.status not in {"IN_YARD", "AT_DOCK"}:
        raise AppError(409, "ENTRY_NOT_READY", "La unidad no está en patio para abrir recibo")
    current = await session.scalar(
        select(Operation).where(Operation.yard_entry_id == entry.id, Operation.status != "COMPLETED")
    )
    seal_mismatch = False
    compared = payload.seal_number
    if compared and entry.seal_number_in and compared != entry.seal_number_in:
        seal_mismatch = True
    elif compared and not entry.seal_number_in:
        entry.seal_number_in = compared
    if current is not None:
        folio_var.set(current.folio)
        if seal_mismatch and current.status != "QUARANTINE_STOPPER":
            current.status = "QUARANTINE_STOPPER"
            await open_incident(
                session,
                operation_id=current.id,
                incident_type="SEAL_MISMATCH",
                severity="STOPPER",
                device_captured_at=as_business_time(payload.device_captured_at),
            )
        return current, False

    operation = Operation(
        folio=make_code("OP"),
        client_id=entry.client_id,
        yard_entry_id=entry.id,
        flow_type=FLOW_BY_ARRIVAL[entry.operation_type],
        status="QUARANTINE_STOPPER" if seal_mismatch else "RECEIVING",
        is_ready_for_pedimento=False,
    )
    session.add(operation)
    await session.flush()
    folio_var.set(operation.folio)
    if seal_mismatch:
        await open_incident(
            session,
            operation_id=operation.id,
            incident_type="SEAL_MISMATCH",
            severity="STOPPER",
            device_captured_at=as_business_time(payload.device_captured_at),
        )
    return operation, True


async def list_entries(session: AsyncSession, principal: Principal, status: str | None, limit: int):
    stmt = scope_client(select(YardEntry), principal, YardEntry.client_id)
    if status:
        stmt = stmt.where(YardEntry.status == status)
    stmt = stmt.order_by(YardEntry.check_in_at.desc()).limit(limit)
    return (await session.execute(stmt)).scalars().all()


async def occupancy(session: AsyncSession, principal: Principal) -> list[dict]:
    stmt = select(Client, YardRule).join(YardRule, YardRule.client_id == Client.id).where(Client.is_active.is_(True))
    stmt = scope_client(stmt, principal, Client.id)
    rows = (await session.execute(stmt.order_by(Client.code))).all()
    result = []
    for client, rule in rows:
        occupying = await session.scalar(
            select(func.count())
            .select_from(YardEntry)
            .where(YardEntry.client_id == client.id, YardEntry.status.in_(YARD_OCCUPYING))
        )
        blocked = await session.scalar(
            select(func.count())
            .select_from(YardEntry)
            .where(YardEntry.client_id == client.id, YardEntry.status == "BLOCKED_OVERLIMIT")
        )
        result.append(
            {
                "client_id": str(client.id),
                "client_code": client.code,
                "client_name": client.name,
                "occupying": int(occupying or 0),
                "blocked": int(blocked or 0),
                "max_trailers_allowed": rule.max_trailers_allowed,
                "warning_threshold_pct": rule.warning_threshold_pct,
                "free_stay_hours": rule.free_stay_hours,
            }
        )
    return result


async def generate_demurrage(session: AsyncSession) -> int:
    now = utcnow()
    entries = (
        await session.execute(
            select(YardEntry)
            .where(YardEntry.status.in_(YARD_OCCUPYING), YardEntry.free_stay_expires_at < now)
            .with_for_update(skip_locked=True)
        )
    ).scalars().all()
    created = 0
    for entry in entries:
        rule = await session.scalar(select(YardRule).where(YardRule.client_id == entry.client_id))
        if rule is None or not rule.auto_generate_os:
            continue
        exists = await session.scalar(
            select(ServiceOrder.id).where(
                ServiceOrder.yard_entry_id == entry.id,
                ServiceOrder.charge_type == "YARD_DEMURRAGE",
            )
        )
        if exists is not None:
            continue
        elapsed_seconds = max(0, int((now - entry.free_stay_expires_at).total_seconds()))
        days = max(1, (elapsed_seconds + 86399) // 86400)
        amount = (rule.daily_demurrage_rate * days).quantize(Decimal("0.01"))
        try:
            async with session.begin_nested():
                session.add(
                    ServiceOrder(
                        os_number=make_code("OS"),
                        client_id=entry.client_id,
                        yard_entry_id=entry.id,
                        charge_type="YARD_DEMURRAGE",
                        amount=amount,
                        currency="USD",
                        status="PENDING_APPROVAL",
                        generated_by_ai=False,
                        notes=f"Estadía fuera de las {rule.free_stay_hours} h libres ({days} día(s))",
                    )
                )
                await session.flush()
            created += 1
        except IntegrityError:
            continue
    return created

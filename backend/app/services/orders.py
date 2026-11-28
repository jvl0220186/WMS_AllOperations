from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import Principal
from app.models import Operation, ServiceOrder, YardEntry, YardRule
from app.schemas.dto import ServiceOrderIn
from app.services.access import scope_client, visible_client
from app.services.clock import utcnow
from app.services.numbering import make_code


async def create_order(session: AsyncSession, principal: Principal, payload: ServiceOrderIn) -> ServiceOrder:
    visible_client(principal, payload.client_id)
    if payload.yard_entry_id:
        entry = await session.get(YardEntry, payload.yard_entry_id)
        if entry is None or entry.client_id != payload.client_id:
            raise AppError(422, "YARD_ENTRY_MISMATCH", "La visita no pertenece al cliente")
    if payload.operation_id:
        operation = await session.get(Operation, payload.operation_id)
        if operation is None or operation.client_id != payload.client_id:
            raise AppError(422, "OPERATION_MISMATCH", "La operación no pertenece al cliente")
    order = ServiceOrder(
        os_number=make_code("OS"),
        client_id=payload.client_id,
        yard_entry_id=payload.yard_entry_id,
        operation_id=payload.operation_id,
        charge_type=payload.charge_type,
        amount=payload.amount,
        currency="USD",
        status="PENDING_APPROVAL",
        generated_by_ai=False,
        notes=payload.notes,
    )
    session.add(order)
    await session.flush()
    return order


async def approve_order(session: AsyncSession, principal: Principal, order_id: uuid.UUID) -> ServiceOrder:
    order = await session.get(ServiceOrder, order_id, with_for_update=True)
    if order is None:
        raise AppError(404, "NOT_FOUND", "La orden de servicio no existe")
    visible_client(principal, order.client_id)
    if order.status != "PENDING_APPROVAL":
        raise AppError(409, "OS_NOT_PENDING", "La orden no está pendiente de aprobación")
    order.status = "APPROVED"
    if order.charge_type == "OVERLIMIT_ACCESS" and order.yard_entry_id:
        entry = await session.get(YardEntry, order.yard_entry_id, with_for_update=True)
        if entry is not None and entry.status == "BLOCKED_OVERLIMIT":
            rule = await session.scalar(select(YardRule).where(YardRule.client_id == entry.client_id))
            hours = rule.free_stay_hours if rule else 24
            now = utcnow()
            entry.status = "IN_YARD"
            entry.check_in_at = now
            entry.free_stay_expires_at = now + timedelta(hours=hours)
    await session.flush()
    return order


async def bill_order(session: AsyncSession, principal: Principal, order_id: uuid.UUID) -> ServiceOrder:
    order = await session.get(ServiceOrder, order_id, with_for_update=True)
    if order is None:
        raise AppError(404, "NOT_FOUND", "La orden de servicio no existe")
    visible_client(principal, order.client_id)
    if order.status != "APPROVED":
        raise AppError(409, "OS_NOT_APPROVED", "Solo se factura una orden aprobada")
    order.status = "BILLED"
    await session.flush()
    return order


async def list_orders(session: AsyncSession, principal: Principal, status: str | None, limit: int):
    stmt = scope_client(select(ServiceOrder), principal, ServiceOrder.client_id)
    if status:
        stmt = stmt.where(ServiceOrder.status == status)
    stmt = stmt.order_by(ServiceOrder.created_at.desc()).limit(limit)
    return (await session.execute(stmt)).scalars().all()

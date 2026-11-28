from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user, get_redis, get_storage, require_approver
from app.api.v1.idem import run_idempotent
from app.core.database import get_session
from app.core.errors import AppError
from app.core.security import Principal
from app.models import InventoryUnit, Operation, QuarantineIncident
from app.present import incident_dict
from app.schemas.dto import ResolveIn
from app.services.access import scope_client
from app.services.incidents import resolve_incident
from app.services.inventory import release_unit

router = APIRouter()


@router.get("")
async def incidents(
    status: str | None = None,
    limit: int = 200,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(get_current_user),
):
    stmt = select(QuarantineIncident).join(Operation, Operation.id == QuarantineIncident.operation_id)
    stmt = scope_client(stmt, user, Operation.client_id)
    if status:
        stmt = stmt.where(QuarantineIncident.status == status)
    stmt = stmt.order_by(QuarantineIncident.created_at.desc()).limit(min(max(limit, 1), 200))
    rows = (await session.execute(stmt)).scalars().all()
    return [incident_dict(row) for row in rows]


@router.post("/{incident_id}/resolve")
async def resolve(
    incident_id: uuid.UUID,
    payload: ResolveIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(require_approver),
    redis=Depends(get_redis),
    storage=Depends(get_storage),
):
    if payload.evidence_object_key:
        digest = await storage.sha256(payload.evidence_object_key)
        if digest is None:
            raise AppError(422, "EVIDENCE_MISSING", "La evidencia de cierre no está en el almacén")

    async def produce() -> dict:
        incident = await resolve_incident(session, user, incident_id, payload)
        if payload.release_unit and incident.inventory_unit_id:
            unit = await session.get(InventoryUnit, incident.inventory_unit_id, with_for_update=True)
            if unit is not None:
                await release_unit(session, user, unit, payload.resolution_notes)
        return incident_dict(incident)

    return await run_idempotent(session, redis, request, user, payload.model_dump_json(), 200, produce)

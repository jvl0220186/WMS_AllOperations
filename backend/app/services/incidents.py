from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import Principal
from app.models import NotificationRule, Operation, QuarantineIncident
from app.services.access import visible_client
from app.services.clock import utcnow

EXTERNAL_NOTE = "WhatsApp, voz y push no están configurados. El escalamiento queda en la bitácora."


async def rule_for(session: AsyncSession, event_code: str) -> NotificationRule | None:
    return await session.scalar(
        select(NotificationRule)
        .where(NotificationRule.event_code == event_code, NotificationRule.is_active.is_(True))
        .order_by(NotificationRule.sla_minutes.asc())
    )


async def open_incident(
    session: AsyncSession,
    *,
    operation_id: uuid.UUID,
    incident_type: str,
    severity: str,
    inventory_unit_id: uuid.UUID | None = None,
    device_captured_at=None,
) -> QuarantineIncident:
    existing = await session.scalar(
        select(QuarantineIncident).where(
            QuarantineIncident.operation_id == operation_id,
            QuarantineIncident.incident_type == incident_type,
            QuarantineIncident.inventory_unit_id == inventory_unit_id,
            QuarantineIncident.status != "RESOLVED",
        )
    )
    if existing is not None:
        return existing
    rule = await rule_for(session, incident_type)
    minutes = rule.sla_minutes if rule else 30
    role = rule.target_role if rule else "SUPERVISOR"
    now = utcnow()
    incident = QuarantineIncident(
        operation_id=operation_id,
        inventory_unit_id=inventory_unit_id,
        incident_type=incident_type,
        severity=severity,
        status="OPEN",
        current_escalation_level=1,
        sla_due_at=now + timedelta(minutes=minutes),
        device_captured_at=device_captured_at,
        ai_orchestration_log=[
            {
                "at": now.isoformat(),
                "action": "OPENED",
                "target_role": role,
                "external_channels": "not_configured",
                "note": EXTERNAL_NOTE,
            }
        ],
    )
    session.add(incident)
    await session.flush()
    return incident


async def escalate_due(session: AsyncSession) -> int:
    now = utcnow()
    rows = (
        await session.execute(
            select(QuarantineIncident)
            .where(
                QuarantineIncident.status.in_(("OPEN", "ESCALATED")),
                QuarantineIncident.sla_due_at < now,
                QuarantineIncident.current_escalation_level < 4,
            )
            .with_for_update(skip_locked=True)
        )
    ).scalars().all()
    count = 0
    for incident in rows:
        rule = await rule_for(session, incident.incident_type)
        minutes = rule.sla_minutes if rule else 30
        incident.current_escalation_level += 1
        incident.status = "ESCALATED"
        incident.sla_due_at = now + timedelta(minutes=minutes)
        incident.ai_orchestration_log = [
            *(incident.ai_orchestration_log or []),
            {
                "at": now.isoformat(),
                "action": "ESCALATED_LOCAL",
                "level": incident.current_escalation_level,
                "target_role": rule.target_role if rule else "SUPERVISOR",
                "external_channels": "not_configured",
                "note": EXTERNAL_NOTE,
            },
        ]
        count += 1
    return count


async def resolve_incident(session: AsyncSession, principal: Principal, incident_id: uuid.UUID, payload) -> QuarantineIncident:
    incident = await session.get(QuarantineIncident, incident_id, with_for_update=True)
    if incident is None or incident.status == "RESOLVED":
        raise AppError(404, "NOT_FOUND", "La incidencia no está abierta")
    operation = await session.get(Operation, incident.operation_id)
    if operation is None:
        raise AppError(404, "NOT_FOUND", "La incidencia no está abierta")
    visible_client(principal, operation.client_id)
    incident.status = "RESOLVED"
    incident.resolved_by = principal.id
    incident.resolution_notes = payload.resolution_notes
    incident.resolution_evidence_key = payload.evidence_object_key
    now = utcnow()
    incident.ai_orchestration_log = [
        *(incident.ai_orchestration_log or []),
        {
            "at": now.isoformat(),
            "action": "RESOLVED",
            "user_id": str(principal.id),
            "external_channels": "not_configured",
        },
    ]
    await session.flush()
    return incident

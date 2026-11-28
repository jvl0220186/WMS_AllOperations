"""Datos locales idempotentes: un cliente, el mapa mínimo de bodega y los usuarios de piso."""

from __future__ import annotations

import asyncio
import logging
from decimal import Decimal

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import get_sessionmaker
from app.core.logging import configure_logging
from app.core.security import hash_password
from app.models import Client, Location, NotificationRule, User, UserPermission, WarehouseZone, YardRule

log = logging.getLogger("wms.seed")

RULES = [
    ("YARD_OVERLIMIT", "STOPPER", "SUPERVISOR", 15),
    ("YARD_DEMURRAGE", "HIGH", "SUPERVISOR", 60),
    ("SEAL_MISMATCH", "STOPPER", "SUPERVISOR", 15),
    ("MISSING_PKL", "HIGH", "SUPERVISOR", 60),
    ("MISSING_INVOICE", "HIGH", "SUPERVISOR", 60),
    ("NO_ORIGIN_LABELS", "MEDIUM", "TEAM_LEADER", 120),
    ("PHYSICAL_DAMAGE", "HIGH", "SUPERVISOR", 30),
]

ZONES = [
    ("GEN", "General", "GENERAL"),
    ("HAZ", "Hazmat", "HAZMAT"),
    ("INB", "In-Bond", "INBOND"),
    ("QUA", "Cuarentena", "QUARANTINE"),
    ("DMG", "Dañado", "DAMAGED"),
]

LOCATIONS = [
    ("GEN", "Z1-A01-R01-N1", "A01", "R01", "N1", 10),
    ("HAZ", "Z-HAZ-A01-R01-N1", "A01", "R01", "N1", 110),
    ("INB", "Z-INB-A01-R01-N1", "A01", "R01", "N1", 210),
    ("QUA", "Z-QUA-A01-R01-N1", "A01", "R01", "N1", 310),
    ("DMG", "Z-DMG-A01-R01-N1", "A01", "R01", "N1", 410),
]


async def seed() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    password = settings.seed_password
    if not password:
        log.info("SEED_PASSWORD vacío: no se cargan datos iniciales")
        return
    if len(password) < 10 or len(password.encode()) > 72:
        raise SystemExit("SEED_PASSWORD debe tener entre 10 y 72 bytes")

    maker = get_sessionmaker()
    async with maker() as session:
        client = await session.scalar(select(Client).where(Client.code == "CLI-DEMO"))
        if client is None:
            client = Client(code="CLI-DEMO", name="Automotive Demo Laredo", tax_id="12-3456789")
            session.add(client)
            await session.flush()
            session.add(
                YardRule(
                    client_id=client.id,
                    max_trailers_allowed=5,
                    warning_threshold_pct=80,
                    free_stay_hours=24,
                    daily_demurrage_rate=Decimal("75.00"),
                )
            )
        zones = {}
        for code, name, zone_type in ZONES:
            zone = await session.scalar(select(WarehouseZone).where(WarehouseZone.code == code))
            if zone is None:
                zone = WarehouseZone(code=code, name=name, zone_type=zone_type)
                session.add(zone)
                await session.flush()
            zones[code] = zone
        for zone_code, barcode, aisle, rack, level, sequence in LOCATIONS:
            exists = await session.scalar(select(Location).where(Location.barcode == barcode))
            if exists is None:
                session.add(
                    Location(
                        zone_id=zones[zone_code].id,
                        barcode=barcode,
                        aisle=aisle,
                        rack=rack,
                        level=level,
                        pick_sequence=sequence,
                        max_pallets=2,
                    )
                )
        for event_code, severity, role, minutes in RULES:
            exists = await session.scalar(
                select(NotificationRule).where(
                    NotificationRule.event_code == event_code,
                    NotificationRule.target_role == role,
                )
            )
            if exists is None:
                session.add(
                    NotificationRule(
                        event_code=event_code,
                        severity=severity,
                        target_role=role,
                        sla_minutes=minutes,
                        is_active=True,
                    )
                )
        accounts = [
            ("director@laredo.local", "Dirección Laredo", "DIRECTOR", None, ["GUARD", "RECEIPT", "WAREHOUSE", "GLOSA", "COMPLIANCE", "ADMIN"]),
            ("supervisor@laredo.local", "Supervisor de patio", "SUPERVISOR", None, ["GUARD", "RECEIPT", "WAREHOUSE", "GLOSA"]),
            ("guardia@laredo.local", "Guardia de caseta", "OPERATOR", None, ["GUARD"]),
            ("bodega@laredo.local", "Operación de bodega", "OPERATOR", None, ["RECEIPT", "WAREHOUSE"]),
            ("cliente@laredo.local", "Contacto cliente demo", "CLIENT", client.id, []),
        ]
        password_hash = hash_password(password)
        for email, full_name, role, client_id, permissions in accounts:
            user = await session.scalar(select(User).where(User.email == email))
            if user is None:
                user = User(
                    email=email,
                    full_name=full_name,
                    password_hash=password_hash,
                    role=role,
                    client_id=client_id,
                )
                session.add(user)
                await session.flush()
                for permission in permissions:
                    session.add(UserPermission(user_id=user.id, permission=permission))
        await session.commit()
    log.info("Datos iniciales listos")


def main() -> None:
    asyncio.run(seed())


if __name__ == "__main__":
    main()

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.core.errors import AppError


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_business_time(device_captured_at: datetime | None) -> datetime:
    """Hora del hecho. Si el dispositivo la manda, manda ella; si no, la del servidor."""
    now = utcnow()
    if device_captured_at is None:
        return now
    if device_captured_at.tzinfo is None:
        raise AppError(422, "DEVICE_TIME_NAIVE", "La hora del dispositivo debe incluir zona horaria")
    moment = device_captured_at.astimezone(timezone.utc)
    if moment > now + timedelta(minutes=5):
        raise AppError(422, "DEVICE_TIME_IN_FUTURE", "La hora del dispositivo está en el futuro")
    if moment < now - timedelta(days=30):
        raise AppError(422, "DEVICE_TIME_TOO_OLD", "La hora del dispositivo supera 30 días")
    return moment

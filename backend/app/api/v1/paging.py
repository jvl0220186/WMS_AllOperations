from __future__ import annotations

import base64
from datetime import datetime

from app.core.errors import AppError


def encode_cursor(moment: datetime, ident: int) -> str:
    raw = f"{moment.isoformat()}|{ident}"
    return base64.urlsafe_b64encode(raw.encode()).decode()


def decode_cursor(value: str) -> tuple[datetime, int]:
    try:
        raw = base64.urlsafe_b64decode(value.encode()).decode()
        moment, ident = raw.split("|", 1)
        return datetime.fromisoformat(moment), int(ident)
    except Exception as exc:
        raise AppError(422, "BAD_CURSOR", "El cursor de paginación no es válido") from exc

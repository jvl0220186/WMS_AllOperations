from __future__ import annotations

import uuid

from sqlalchemy import Select

from app.core.errors import AppError
from app.core.security import Principal


def visible_client(principal: Principal, client_id: uuid.UUID) -> None:
    if principal.role == "CLIENT" and principal.client_id != client_id:
        raise AppError(404, "NOT_FOUND", "No encontrado")


def scope_client(stmt: Select, principal: Principal, column) -> Select:
    if principal.role == "CLIENT":
        return stmt.where(column == principal.client_id)
    return stmt

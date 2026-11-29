from __future__ import annotations

import uuid

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.errors import AppError
from app.core.security import Principal, bind_principal, decode_token, principal_from_user
from app.domain.constants import APPROVER_ROLES, CONFIG_ROLES, FLOOR_ROLES
from app.models import User


def client_ip(request: Request) -> str:
    from app.core.config import get_settings

    if get_settings().trust_proxy:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host or "unknown"
    return "unknown"


async def get_redis(request: Request):
    return request.app.state.redis


async def get_storage(request: Request):
    return request.app.state.storage


async def get_current_user(
    request: Request,
    session: AsyncSession = Depends(get_session),
    redis=Depends(get_redis),
) -> Principal:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise AppError(401, "NOT_AUTHENTICATED", "Falta el token de acceso")
    payload = decode_token(header.split(" ", 1)[1].strip())
    if payload.get("typ") != "access":
        raise AppError(401, "INVALID_TOKEN", "Token inválido o vencido")
    if await redis.get(f"revoked_access:{payload.get('jti')}"):
        raise AppError(401, "TOKEN_REVOKED", "La sesión fue cerrada")
    try:
        user_id = uuid.UUID(payload["sub"])
    except (KeyError, ValueError) as exc:
        raise AppError(401, "INVALID_TOKEN", "Token inválido o vencido") from exc
    user = await session.get(User, user_id)
    if user is None or not user.is_active:
        raise AppError(401, "NOT_AUTHENTICATED", "Usuario inactivo o inexistente")
    principal = await principal_from_user(session, user)
    bind_principal(principal)
    return principal


def require_roles(*roles: str):
    async def dependency(user: Principal = Depends(get_current_user)) -> Principal:
        if user.role not in roles:
            raise AppError(403, "FORBIDDEN", "Rol insuficiente")
        return user

    return dependency


def require_permission(*permissions: str, allow_roles: tuple[str, ...] = FLOOR_ROLES):
    async def dependency(user: Principal = Depends(get_current_user)) -> Principal:
        if user.role in allow_roles or any(item in user.permissions for item in permissions):
            return user
        raise AppError(403, "FORBIDDEN", "Permiso insuficiente")

    return dependency


require_config = require_roles(*CONFIG_ROLES)
require_approver = require_roles(*APPROVER_ROLES)
require_guard = require_permission("GUARD")
require_receipt = require_permission("RECEIPT", "WAREHOUSE")
require_warehouse = require_permission("WAREHOUSE")

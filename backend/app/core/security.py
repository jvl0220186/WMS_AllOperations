from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import user_id_var
from app.models import User, UserPermission


@dataclass(frozen=True)
class Principal:
    id: uuid.UUID
    email: str
    full_name: str
    role: str
    client_id: uuid.UUID | None
    permissions: frozenset[str]


_dummy_hash: str | None = None


def hash_password(password: str) -> str:
    settings = get_settings()
    digest = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=settings.password_rounds))
    return digest.decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def dummy_password_hash() -> str:
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = hash_password("not-a-real-password")
    return _dummy_hash


def _encode(payload: dict) -> str:
    settings = get_settings()
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    if isinstance(token, bytes):
        return token.decode("utf-8")
    return token


def decode_token(token: str) -> dict:
    settings = get_settings()
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError as exc:
        raise AppError(401, "INVALID_TOKEN", "Token inválido o vencido") from exc


def create_access_token(principal: Principal) -> tuple[str, str, int]:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    jti = str(uuid.uuid4())
    payload = {
        "sub": str(principal.id),
        "role": principal.role,
        "permissions": sorted(principal.permissions),
        "client_id": str(principal.client_id) if principal.client_id else None,
        "jti": jti,
        "typ": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.access_token_minutes)).timestamp()),
    }
    return _encode(payload), jti, settings.access_token_seconds


def create_refresh_token(user_id: uuid.UUID, family_id: str) -> tuple[str, str]:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    jti = str(uuid.uuid4())
    payload = {
        "sub": str(user_id),
        "jti": jti,
        "family_id": family_id,
        "typ": "refresh",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(days=settings.refresh_token_days)).timestamp()),
    }
    return _encode(payload), jti


async def principal_from_user(session: AsyncSession, user: User) -> Principal:
    rows = (
        await session.execute(select(UserPermission.permission).where(UserPermission.user_id == user.id))
    ).scalars().all()
    return Principal(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        client_id=user.client_id,
        permissions=frozenset(rows),
    )


async def store_refresh(redis, user_id: uuid.UUID, jti: str, family_id: str) -> None:
    settings = get_settings()
    payload = json.dumps({"user_id": str(user_id), "family_id": family_id, "status": "active"})
    await redis.set(f"refresh:{jti}", payload, ex=settings.refresh_token_seconds)
    await redis.sadd(f"family:{family_id}", jti)
    await redis.expire(f"family:{family_id}", settings.refresh_token_seconds)


async def rotate_refresh(redis, token: str) -> tuple[uuid.UUID, str]:
    """Rota el refresh. Si el token ya se usó, revoca la familia completa."""
    settings = get_settings()
    payload = decode_token(token)
    if payload.get("typ") != "refresh":
        raise AppError(401, "INVALID_TOKEN", "Token inválido o vencido")
    family_id = payload.get("family_id")
    jti = payload.get("jti")
    user_id = uuid.UUID(payload["sub"])
    if not family_id or not jti:
        raise AppError(401, "INVALID_TOKEN", "Token inválido o vencido")
    if await redis.get(f"revoked_family:{family_id}"):
        raise AppError(401, "REFRESH_REUSE", "La sesión fue revocada")

    raw = await redis.get(f"refresh:{jti}")
    if raw is None:
        raise AppError(401, "INVALID_TOKEN", "Token inválido o vencido")
    stored = json.loads(raw)
    if stored.get("status") == "used":
        members = await redis.smembers(f"family:{family_id}")
        for member in members:
            await redis.delete(f"refresh:{member}")
        await redis.delete(f"family:{family_id}")
        await redis.set(f"revoked_family:{family_id}", "1", ex=settings.refresh_token_seconds)
        raise AppError(401, "REFRESH_REUSE", "Se reutilizó un refresh token. La sesión quedó revocada")

    ttl = await redis.ttl(f"refresh:{jti}")
    stored["status"] = "used"
    await redis.set(f"refresh:{jti}", json.dumps(stored), ex=ttl if isinstance(ttl, int) and ttl > 0 else 60)
    new_token, new_jti = create_refresh_token(user_id, family_id)
    await store_refresh(redis, user_id, new_jti, family_id)
    return user_id, new_token


async def revoke_access(redis, jti: str, exp: int) -> None:
    remaining = exp - int(datetime.now(timezone.utc).timestamp())
    if remaining > 0:
        await redis.set(f"revoked_access:{jti}", "1", ex=remaining)


def bind_principal(principal: Principal) -> None:
    user_id_var.set(str(principal.id))

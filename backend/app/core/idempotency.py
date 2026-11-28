from __future__ import annotations

import hashlib
import json
import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.core.errors import AppError
from app.models import IdempotencyKey

IDEMPOTENCY_TTL_SECONDS = 24 * 60 * 60


def canonical_hash(method: str, path: str, canonical: str) -> str:
    return hashlib.sha256(f"{method}|{path}|{canonical}".encode("utf-8")).hexdigest()


def _parse_key(header: str | None) -> uuid.UUID:
    if not header:
        raise AppError(400, "IDEMPOTENCY_KEY_REQUIRED", "Falta el header X-Idempotency-Key")
    try:
        return uuid.UUID(header)
    except ValueError as exc:
        raise AppError(400, "IDEMPOTENCY_KEY_INVALID", "X-Idempotency-Key debe ser un UUID") from exc


async def reserve(
    session: AsyncSession,
    redis,
    request: Request,
    user_id: uuid.UUID,
    request_hash: str,
) -> tuple[int, dict] | None:
    key = _parse_key(request.headers.get("x-idempotency-key"))
    cache_key = f"idem:{user_id}:{key}"
    cached = await redis.get(cache_key)
    if cached:
        stored = json.loads(cached)
        if stored["hash"] != request_hash:
            raise AppError(409, "IDEMPOTENCY_BODY_MISMATCH", "La llave de idempotencia ya se usó con otro cuerpo")
        return int(stored["status"]), stored["body"]

    existing = await session.scalar(
        select(IdempotencyKey).where(
            IdempotencyKey.user_id == user_id,
            IdempotencyKey.idempotency_key == key,
        )
    )
    if existing is not None:
        if existing.request_hash != request_hash:
            raise AppError(409, "IDEMPOTENCY_BODY_MISMATCH", "La llave de idempotencia ya se usó con otro cuerpo")
        if existing.state == "COMPLETED":
            return existing.response_status, existing.response_body
        raise AppError(409, "IDEMPOTENCY_IN_PROGRESS", "Esa operación todavía se está procesando")

    row = IdempotencyKey(
        idempotency_key=key,
        user_id=user_id,
        request_hash=request_hash,
        state="PENDING",
        response_status=0,
        response_body={},
    )
    session.add(row)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise AppError(409, "IDEMPOTENCY_IN_PROGRESS", "Esa operación todavía se está procesando") from exc
    request.state.idem_row_id = row.id
    request.state.idem_cache_key = cache_key
    request.state.idem_hash = request_hash
    return None


async def complete(session: AsyncSession, request: Request, status: int, body: dict) -> None:
    row_id = getattr(request.state, "idem_row_id", None)
    if row_id is None:
        return
    row = await session.get(IdempotencyKey, row_id)
    if row is None:
        return
    row.state = "COMPLETED"
    row.response_status = status
    row.response_body = body
    request.state.idem_cache = (
        request.state.idem_cache_key,
        json.dumps({"hash": request.state.idem_hash, "status": status, "body": body}, default=str),
        IDEMPOTENCY_TTL_SECONDS,
    )

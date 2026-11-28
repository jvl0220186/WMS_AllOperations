from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.idempotency import canonical_hash, complete, reserve
from app.core.security import Principal


async def run_idempotent(
    session: AsyncSession,
    redis,
    request: Request,
    user: Principal,
    canonical: str,
    status: int,
    producer: Callable[[], Awaitable[dict]],
) -> JSONResponse:
    digest = canonical_hash(request.method, request.url.path, canonical)
    replay = await reserve(session, redis, request, user.id, digest)
    if replay is not None:
        return JSONResponse(status_code=replay[0], content=replay[1])
    body = await producer()
    await complete(session, request, status, body)
    return JSONResponse(status_code=status, content=body)

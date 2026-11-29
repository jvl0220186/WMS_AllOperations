from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from redis.asyncio import Redis

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import configure_logging, folio_var, request_id_var, user_id_var
from app.services.storage import MinioStorage, build_storage

log = logging.getLogger("wms.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    storage = build_storage(settings)
    if isinstance(storage, MinioStorage):
        import asyncio

        await asyncio.to_thread(storage.ensure_bucket)
    if settings.redis_url == "memory":
        from fakeredis.aioredis import FakeRedis

        redis = FakeRedis(decode_responses=True)
    else:
        redis = Redis.from_url(settings.redis_url, decode_responses=True)
    app.state.storage = storage
    app.state.redis = redis
    yield
    close = getattr(redis, "aclose", None)
    if close:
        await close()


class AccessLogMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope, receive)
        request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        token_request = request_id_var.set(request_id)
        token_user = user_id_var.set(None)
        token_folio = folio_var.set(request.headers.get("x-operation-folio"))
        start = time.perf_counter()
        status_code = 500

        async def send_wrapper(message):
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = list(message.get("headers") or [])
                headers.append((b"x-request-id", request_id.encode()))
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            log.info(
                "request",
                extra={
                    "latency_ms": latency_ms,
                    "status_code": status_code,
                    "path": request.url.path,
                    "method": request.method,
                },
            )
            request_id_var.reset(token_request)
            user_id_var.reset(token_user)
            folio_var.reset(token_folio)


class IdempotencyCacheMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope, receive)
        await self.app(scope, receive, send)
        cached = getattr(request.state, "idem_cache", None)
        if not cached:
            return
        key, payload, ttl = cached
        try:
            await request.app.state.redis.set(key, payload, ex=ttl)
        except Exception:
            log.exception("No se pudo guardar la llave de idempotencia en Redis")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="WMS Laredo", version="0.1.0", lifespan=lifespan)
    app.add_middleware(IdempotencyCacheMiddleware)
    app.add_middleware(AccessLogMiddleware)
    app.add_middleware(GZipMiddleware, minimum_size=1000)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError):
        return JSONResponse(status_code=exc.status, content={"detail": {"code": exc.code, "message": exc.message}})

    app.include_router(api_router)
    return app


app = create_app()

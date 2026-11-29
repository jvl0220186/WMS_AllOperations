from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import client_ip, get_current_user, get_redis
from app.core.config import get_settings
from app.core.database import get_session
from app.core.errors import AppError
from app.core.logging import user_id_var
from app.core.security import (
    Principal,
    bind_principal,
    create_access_token,
    create_refresh_token,
    decode_token,
    dummy_password_hash,
    principal_from_user,
    revoke_access,
    rotate_refresh,
    store_refresh,
    verify_password,
)
from app.models import User
from app.schemas.dto import LoginIn

router = APIRouter()


def _set_refresh_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.cookie_name,
        value=token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        max_age=settings.refresh_token_seconds,
        path="/api/v1/auth",
    )


def _clear_refresh_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(key=settings.cookie_name, path="/api/v1/auth")


async def _bump(redis, key: str) -> None:
    count = await redis.incr(key)
    if int(count) == 1:
        await redis.expire(key, get_settings().login_window_seconds)


@router.post("/login")
async def login(
    payload: LoginIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
    redis=Depends(get_redis),
):
    settings = get_settings()
    email = payload.email
    ip_key = f"loginfail:ip:{client_ip(request)}"
    user_key = f"loginfail:user:{email}"
    ip_count = int(await redis.get(ip_key) or 0)
    user_count = int(await redis.get(user_key) or 0)
    if ip_count >= settings.login_max_failures or user_count >= settings.login_max_failures:
        raise AppError(429, "LOGIN_LOCKED", "Demasiados intentos fallidos. Espere 10 minutos")
    if len(payload.password.encode("utf-8")) > 72:
        await _bump(redis, ip_key)
        await _bump(redis, user_key)
        raise AppError(401, "INVALID_CREDENTIALS", "Credenciales inválidas")

    user = await session.scalar(select(User).where(User.email == email))
    password_hash = user.password_hash if user is not None else dummy_password_hash()
    valid = verify_password(payload.password, password_hash)
    if user is None or not user.is_active or not valid:
        await _bump(redis, ip_key)
        await _bump(redis, user_key)
        raise AppError(401, "INVALID_CREDENTIALS", "Credenciales inválidas")

    await redis.delete(ip_key, user_key)
    principal = await principal_from_user(session, user)
    bind_principal(principal)
    access, _jti, expires_in = create_access_token(principal)
    family_id = str(uuid.uuid4())
    refresh, refresh_jti = create_refresh_token(principal.id, family_id)
    await store_refresh(redis, principal.id, refresh_jti, family_id)
    mobile = request.headers.get("x-client-type", "").lower() == "mobile"
    body = {"access_token": access, "token_type": "bearer", "expires_in": expires_in}
    if mobile:
        body["refresh_token"] = refresh
    response = Response(content=json.dumps(body), media_type="application/json")
    _set_refresh_cookie(response, refresh)
    return response


@router.post("/refresh")
async def refresh(request: Request, session: AsyncSession = Depends(get_session), redis=Depends(get_redis)):
    settings = get_settings()
    token = request.cookies.get(settings.cookie_name)
    if request.headers.get("content-type", "").startswith("application/json"):
        raw = await request.body()
        if raw:
            try:
                data = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise AppError(400, "BAD_JSON", "El cuerpo no es JSON") from exc
            if isinstance(data, dict) and data.get("refresh_token"):
                token = data["refresh_token"]
    if not token:
        raise AppError(401, "NOT_AUTHENTICATED", "Falta el refresh token")
    user_id, new_refresh = await rotate_refresh(redis, token)
    user = await session.get(User, user_id)
    if user is None or not user.is_active:
        raise AppError(401, "NOT_AUTHENTICATED", "Usuario inactivo o inexistente")
    principal = await principal_from_user(session, user)
    bind_principal(principal)
    access, _jti, expires_in = create_access_token(principal)
    mobile = request.headers.get("x-client-type", "").lower() == "mobile"
    body = {"access_token": access, "token_type": "bearer", "expires_in": expires_in}
    if mobile:
        body["refresh_token"] = new_refresh
    response = Response(content=json.dumps(body), media_type="application/json")
    _set_refresh_cookie(response, new_refresh)
    return response


@router.post("/logout")
async def logout(
    request: Request,
    user: Principal = Depends(get_current_user),
    redis=Depends(get_redis),
):
    settings = get_settings()
    header = request.headers.get("authorization", "")
    payload = decode_token(header.split(" ", 1)[1].strip())
    await revoke_access(redis, payload["jti"], int(payload["exp"]))
    refresh_token = request.cookies.get(settings.cookie_name)
    if refresh_token:
        try:
            refresh_payload = decode_token(refresh_token)
            await redis.delete(f"refresh:{refresh_payload.get('jti')}")
        except AppError:
            pass
    response = Response(status_code=204)
    _clear_refresh_cookie(response)
    user_id_var.set(str(user.id))
    return response


@router.get("/me")
async def me(user: Principal = Depends(get_current_user)):
    return {
        "id": str(user.id),
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "permissions": sorted(user.permissions),
        "client_id": str(user.client_id) if user.client_id else None,
    }

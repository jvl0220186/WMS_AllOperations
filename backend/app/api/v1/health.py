from fastapi import APIRouter, Depends, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_redis
from app.core.database import get_session

router = APIRouter()


@router.get("/ping")
async def ping():
    # Menos de 50 bytes y sin consulta a la base. El piso lo usa como latido.
    return Response(content=b'{"ok":true}', media_type="application/json")


@router.get("/ready")
async def ready(session: AsyncSession = Depends(get_session), redis=Depends(get_redis)):
    await session.execute(text("SELECT 1"))
    await redis.ping()
    return {"ok": True, "db": True, "redis": True}

import asyncio
import logging

from app.services.incidents import escalate_due
from app.services.yard import generate_demurrage
from app.workers.celery_app import celery_app
from app.core.database import new_worker_engine

log = logging.getLogger("wms.worker")


async def _scan() -> dict:
    engine, maker = new_worker_engine()
    try:
        async with maker() as session:
            demurrage = await generate_demurrage(session)
            escalated = await escalate_due(session)
            await session.commit()
        log.info(
            "barrido de patio y SLA",
            extra={"latency_ms": 0, "status_code": 200, "path": "scan_yard_and_sla", "method": "TASK"},
        )
        return {"demurrage_orders": demurrage, "escalated_incidents": escalated}
    finally:
        await engine.dispose()


@celery_app.task(name="app.workers.tasks.scan_yard_and_sla")
def scan_yard_and_sla() -> dict:
    return asyncio.run(_scan())

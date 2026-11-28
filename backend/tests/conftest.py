import os

os.environ["DATABASE_URL"] = "postgresql+asyncpg://wms:wms@127.0.0.1:5432/wms_test"
os.environ["REDIS_URL"] = "memory"
os.environ["STORAGE_BACKEND"] = "memory"
os.environ["JWT_SECRET"] = "test-secret-key-at-least-32-bytes-long"
os.environ["PASSWORD_ROUNDS"] = "4"
os.environ["ENQUEUE_TASKS"] = "false"
os.environ["COOKIE_SECURE"] = "false"
os.environ["SEED_PASSWORD"] = ""
os.environ["TRUST_PROXY"] = "false"

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.core.config import get_settings

get_settings.cache_clear()


@pytest.fixture(scope="session", autouse=True)
def _migrate():
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture(scope="session")
async def app():
    from app.main import app as application

    async with application.router.lifespan_context(application):
        yield application


@pytest.fixture(autouse=True)
async def _clean(app):
    from app.core.database import get_sessionmaker

    maker = get_sessionmaker()
    async with maker() as session:
        await session.execute(
            text(
                """
                TRUNCATE TABLE
                  idempotency_keys,
                  notification_rules,
                  quarantine_incidents,
                  operation_documents,
                  inventory_ledger,
                  inventory_units,
                  service_orders,
                  operations,
                  sku_master,
                  locations,
                  warehouse_zones,
                  yard_entries,
                  yard_rules,
                  user_permissions,
                  users,
                  clients
                RESTART IDENTITY CASCADE
                """
            )
        )
        await session.commit()
    await app.state.redis.flushall()
    yield


@pytest.fixture
async def client(app):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        yield http

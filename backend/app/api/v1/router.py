from fastapi import APIRouter

from app.api.v1 import auth, catalog, documents, health, incidents, inventory, operations, orders, yard

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router, prefix="/health", tags=["health"])
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(catalog.router, tags=["catalog"])
api_router.include_router(yard.router, prefix="/yard", tags=["yard"])
api_router.include_router(orders.router, prefix="/service-orders", tags=["service-orders"])
api_router.include_router(operations.router, prefix="/operations", tags=["operations"])
api_router.include_router(inventory.router, prefix="/inventory", tags=["inventory"])
api_router.include_router(documents.router, tags=["documents"])
api_router.include_router(incidents.router, prefix="/incidents", tags=["incidents"])

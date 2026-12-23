from fastapi import APIRouter

from app.api.v1 import analytics, imports, ops, public, stores

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(stores.router)
api_router.include_router(imports.router)
api_router.include_router(analytics.router)
api_router.include_router(ops.router)
api_router.include_router(public.router)

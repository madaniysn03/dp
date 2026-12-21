from fastapi import APIRouter

from app.api.v1 import imports, stores

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(stores.router)
api_router.include_router(imports.router)
